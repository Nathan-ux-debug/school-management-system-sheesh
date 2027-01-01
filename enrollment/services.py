from django.db import transaction
from finance.services import has_enrollment_hold
from .models import Enrollment, Section, SectionScheduleSlot


def slots_overlap(start_a, end_a, start_b, end_b):
    """Return True when two half-open time intervals [start, end) overlap."""
    return start_a < end_b and start_b < end_a


def find_student_schedule_conflict(student, section):
    """Return a conflict description string if section overlaps an enrolled section in the same term."""
    target_slots = list(section.schedule_slots.all())
    if not target_slots:
        return ''

    enrolled_slots = (
        SectionScheduleSlot.objects.filter(
            section__enrollments__student=student,
            section__enrollments__status='enrolled',
            section__school_year=section.school_year,
            section__semester=section.semester,
        )
        .exclude(section=section)
        .select_related('section__course')
    )

    for target in target_slots:
        for existing in enrolled_slots:
            if target.day_of_week == existing.day_of_week and slots_overlap(
                target.start_time, target.end_time, existing.start_time, existing.end_time
            ):
                return (
                    f'Schedule conflict with {existing.section.course.course_code} - '
                    f'{existing.section.section_code} ({existing.get_day_of_week_display()} '
                    f'{existing.start_time:%H:%M}-{existing.end_time:%H:%M}).'
                )
    return ''


def check_enrollment_eligibility(student, section, ignore_capacity=False, check_holds=True):
    """
    Validate whether a student can enroll in a section.
    Returns (is_eligible: bool, reason: str).
    """
    if check_holds and student is not None and getattr(student, 'pk', None):
        blocked, hold_reason = has_enrollment_hold(student)
        if blocked:
            return False, f'Enrollment blocked by account hold: {hold_reason}'

    if not section.is_active or not section.course.is_active:
        return False, 'This course section is not currently open for enrollment.'

    existing = Enrollment.objects.filter(student=student, section=section).first()
    if existing and existing.status == 'enrolled':
        return False, 'You are already enrolled in this section.'

    same_course_active = Enrollment.objects.filter(
        student=student,
        section__course=section.course,
        section__school_year=section.school_year,
        section__semester=section.semester,
        status='enrolled',
    ).exclude(section=section).exists()
    if same_course_active:
        return False, f'You are already enrolled in another section of {section.course.course_code} this term.'

    if not ignore_capacity and section.is_full():
        return False, 'This section has reached its maximum student capacity.'

    conflict_reason = find_student_schedule_conflict(student, section)
    if conflict_reason:
        return False, conflict_reason

    prerequisites = section.course.prerequisites.all()
    if prerequisites.exists():
        completed_course_ids = set(
            Enrollment.objects.filter(
                student=student,
                status='completed',
            ).exclude(remarks__iexact='Failed').values_list('section__course_id', flat=True)
        )
        missing = [c.course_code for c in prerequisites if c.id not in completed_course_ids]
        if missing:
            return False, f'Missing prerequisite course(s): {", ".join(missing)}.'

    return True, ''


def enroll_student(student, section, override=False):
    """Enroll or re-enroll a student into a section with transactional locking against race conditions."""
    with transaction.atomic():
        locked_section = Section.objects.select_related('course').select_for_update().get(pk=section.pk)
        eligible, reason = check_enrollment_eligibility(
            student,
            locked_section,
            ignore_capacity=override,
            check_holds=not override,
        )
        if not eligible and not override:
            return None, reason

        enrollment, created = Enrollment.objects.get_or_create(
            student=student,
            section=locked_section,
            defaults={'status': 'enrolled'},
        )
        if not created and enrollment.status != 'enrolled':
            enrollment.status = 'enrolled'
            enrollment.save(update_fields=['status'])
    return enrollment, 'Enrolled successfully.'
