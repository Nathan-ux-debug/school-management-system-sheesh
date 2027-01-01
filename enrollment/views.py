import csv
import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from accounts.decorators import role_required
from accounts.models import StudentProfile
from .forms import AcademicTermForm, CourseForm, RoomForm, SectionForm, SectionScheduleSlotForm
from .models import AcademicTerm, Course, Enrollment, Room, Section, SectionScheduleSlot
from .services import check_enrollment_eligibility, enroll_student


def _csv_safe(val):
    if val is None:
        return ''
    if isinstance(val, str) and val.startswith(('=', '+', '-', '@', '\t', '\r')):
        return f"'{val}"
    return val


@role_required('student')
def enrollment_catalog(request):
    """Student self-enrollment catalog and current course schedule."""
    student = request.user.student_profile
    query = request.GET.get('q', '').strip()
    dept = request.GET.get('department', '').strip()

    sections = Section.objects.filter(
        is_active=True,
        course__is_active=True,
    ).select_related('course', 'teacher__user').prefetch_related('course__prerequisites').annotate(
        active_enrolled_count=Count('enrollments', filter=Q(enrollments__status='enrolled'))
    ).order_by('course__course_code', 'section_code')

    if query:
        sections = sections.filter(
            Q(course__course_code__icontains=query)
            | Q(course__course_name__icontains=query)
            | Q(section_code__icontains=query)
        )
    if dept:
        sections = sections.filter(course__department__iexact=dept)

    my_enrollments = Enrollment.objects.filter(
        student=student,
        status='enrolled',
    ).select_related('section__course', 'section__teacher__user')

    enrolled_section_ids = set(my_enrollments.values_list('section_id', flat=True))
    departments = Course.objects.filter(is_active=True).values_list('department', flat=True).distinct().order_by('department')

    paginator = Paginator(sections, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    section_rows = []
    for sec in page_obj:
        eligible, reason = check_enrollment_eligibility(student, sec)
        section_rows.append({
            'section': sec,
            'is_enrolled': sec.id in enrolled_section_ids,
            'eligible': eligible,
            'reason': reason,
        })

    return render(request, 'enrollment/catalog.html', {
        'student': student,
        'section_rows': section_rows,
        'page_obj': page_obj,
        'my_enrollments': my_enrollments,
        'departments': departments,
        'query': query,
        'selected_dept': dept,
    })


@role_required('student')
def student_enroll_action(request, section_id):
    if request.method != 'POST':
        return redirect('enrollment_catalog')

    student = request.user.student_profile
    section = get_object_or_404(Section, pk=section_id)
    enrollment, msg = enroll_student(student, section)
    if enrollment:
        messages.success(request, f'Enrolled in {section.course.course_code} - {section.section_code}.')
    else:
        messages.error(request, msg)
    return redirect('enrollment_catalog')


@role_required('student')
def student_drop_action(request, enrollment_id):
    if request.method != 'POST':
        return redirect('enrollment_catalog')

    student = request.user.student_profile
    enrollment = get_object_or_404(Enrollment, pk=enrollment_id, student=student, status='enrolled')
    enrollment.status = 'dropped'
    enrollment.save(update_fields=['status'])
    messages.warning(request, f'Dropped {enrollment.section.course.course_code} - {enrollment.section.section_code}.')
    return redirect('enrollment_catalog')


@role_required('registrar', 'dept_head', 'system_admin', 'admin')
def enrollment_manage(request):
    """Registrar / Dept Head / Admin management for courses, sections, and student enrollments."""
    course_form = CourseForm()
    section_form = SectionForm()
    term_form = AcademicTermForm()
    room_form = RoomForm()
    slot_form = SectionScheduleSlotForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_course':
            course_form = CourseForm(request.POST)
            if course_form.is_valid():
                course = course_form.save()
                messages.success(request, f'Course {course.course_code} created.')
                return redirect('enrollment_manage')
        elif action == 'create_section':
            section_form = SectionForm(request.POST)
            if section_form.is_valid():
                section = section_form.save()
                messages.success(request, f'Section {section} created.')
                return redirect('enrollment_manage')
        elif action == 'create_term':
            term_form = AcademicTermForm(request.POST)
            if term_form.is_valid():
                term = term_form.save()
                messages.success(request, f'Academic term {term} saved.')
                return redirect('enrollment_manage')
        elif action == 'create_room':
            room_form = RoomForm(request.POST)
            if room_form.is_valid():
                room = room_form.save()
                messages.success(request, f'Room {room.code} created.')
                return redirect('enrollment_manage')
        elif action == 'create_slot':
            slot_form = SectionScheduleSlotForm(request.POST)
            if slot_form.is_valid():
                slot = slot_form.save()
                messages.success(request, f'Schedule slot added: {slot}.')
                return redirect('enrollment_manage')
            for err in slot_form.non_field_errors():
                messages.error(request, err)
        elif action == 'delete_slot':
            slot = get_object_or_404(SectionScheduleSlot, pk=request.POST.get('slot_id'))
            slot.delete()
            messages.warning(request, 'Schedule slot removed.')
            return redirect('enrollment_manage')
        elif action == 'manual_enroll':
            student = get_object_or_404(StudentProfile, pk=request.POST.get('student_id'))
            section = get_object_or_404(Section, pk=request.POST.get('section_id'))
            override = request.POST.get('override') == 'on'
            enrollment, msg = enroll_student(student, section, override=override)
            if enrollment:
                messages.success(request, f'{student.student_id} enrolled in {section}.')
            else:
                messages.error(request, msg)
            return redirect('enrollment_manage')
        elif action == 'drop_enrollment':
            enrollment = get_object_or_404(Enrollment, pk=request.POST.get('enrollment_id'))
            enrollment.status = 'dropped'
            enrollment.save(update_fields=['status'])
            messages.warning(request, f'Dropped {enrollment.student.student_id} from {enrollment.section}.')
            return redirect('enrollment_manage')

    courses = Course.objects.all().prefetch_related('prerequisites')
    sections_qs = Section.objects.select_related('course', 'teacher__user').annotate(
        active_enrolled_count=Count('enrollments', filter=Q(enrollments__status='enrolled'))
    ).order_by('-school_year', 'course__course_code')
    sections = Paginator(sections_qs, 25).get_page(request.GET.get('sec_page'))
    students = StudentProfile.objects.filter(is_active=True).select_related('user').order_by('student_id')[:500]
    recent_enrollments = Enrollment.objects.select_related('student__user', 'section__course').order_by('-enrollment_date')[:25]
    terms = AcademicTerm.objects.all()[:20]
    rooms = Room.objects.all()[:50]
    schedule_slots = SectionScheduleSlot.objects.select_related(
        'section__course', 'section__teacher__user', 'room'
    ).order_by('section__course__course_code', 'day_of_week', 'start_time')[:100]

    return render(request, 'enrollment/manage.html', {
        'course_form': course_form,
        'section_form': section_form,
        'term_form': term_form,
        'room_form': room_form,
        'slot_form': slot_form,
        'courses': courses,
        'sections': sections,
        'students': students,
        'recent_enrollments': recent_enrollments,
        'terms': terms,
        'rooms': rooms,
        'schedule_slots': schedule_slots,
    })


@login_required
def section_roster(request, section_id):
    """View class roster for a section (teacher of section, registrar, dept_head, or admin)."""
    section = get_object_or_404(Section.objects.select_related('course', 'teacher__user'), pk=section_id)
    allowed = (
        request.user.has_role('registrar', 'dept_head', 'system_admin', 'admin')
        or (request.user.user_type == 'teacher' and section.teacher and section.teacher.user_id == request.user.id)
    )
    if not allowed:
        messages.error(request, 'You do not have permission to view this class roster.')
        return redirect('dashboard_redirect')

    enrollments = Enrollment.objects.filter(
        section=section,
    ).exclude(status='dropped').select_related('student__user').order_by('student__user__last_name', 'student__student_id')

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        safe_course = re.sub(r'[^A-Za-z0-9._-]', '_', section.course.course_code)
        safe_section = re.sub(r'[^A-Za-z0-9._-]', '_', section.section_code)
        response['Content-Disposition'] = f'attachment; filename="roster_{safe_course}_{safe_section}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Student ID', 'Last Name', 'First Name', 'Email', 'Program', 'Year', 'Status', 'Final Grade', 'Remarks'])
        for e in enrollments:
            writer.writerow([
                _csv_safe(e.student.student_id),
                _csv_safe(e.student.user.last_name),
                _csv_safe(e.student.user.first_name),
                _csv_safe(e.student.user.email),
                _csv_safe(e.student.program),
                _csv_safe(e.student.year_level),
                _csv_safe(e.get_status_display()),
                _csv_safe(e.final_grade if e.final_grade is not None else ''),
                _csv_safe(e.remarks),
            ])
        return response

    return render(request, 'enrollment/roster.html', {
        'section': section,
        'enrollments': enrollments,
    })


@role_required('student', 'teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def student_timetable(request):
    """Display weekly timetable of enrolled or taught sections."""
    user = request.user
    is_teacher = user.user_type == 'teacher' and hasattr(user, 'teacher_profile')
    legacy_sections = []

    if user.user_type == 'student' and hasattr(user, 'student_profile'):
        enrollments = Enrollment.objects.filter(
            student=user.student_profile,
            status='enrolled',
        ).select_related('section__course', 'section__teacher__user').prefetch_related('section__schedule_slots__room')
        slots_qs = SectionScheduleSlot.objects.filter(
            section__in=[e.section_id for e in enrollments]
        ).select_related('section__course', 'section__teacher__user', 'room').order_by('start_time')
        legacy_sections = [e.section for e in enrollments if not e.section.schedule_slots.exists()]
        title_label = 'My Weekly Timetable'
    elif is_teacher:
        sections = Section.objects.filter(
            teacher=user.teacher_profile,
            is_active=True,
        ).select_related('course').prefetch_related('schedule_slots__room')
        slots_qs = SectionScheduleSlot.objects.filter(
            section__in=sections
        ).select_related('section__course', 'section__teacher__user', 'room').order_by('start_time')
        legacy_sections = [s for s in sections if not s.schedule_slots.exists()]
        title_label = 'Teaching Timetable'
    else:
        slots_qs = SectionScheduleSlot.objects.filter(
            section__is_active=True
        ).select_related('section__course', 'section__teacher__user', 'room').order_by('start_time')
        title_label = 'Master Section Timetable'

    slots_by_day = {code: [] for code, _ in SectionScheduleSlot.DAY_CHOICES}
    for slot in slots_qs:
        slots_by_day.setdefault(slot.day_of_week, []).append(slot)

    day_columns = [
        {
            'code': code,
            'label': label,
            'slots': slots_by_day.get(code, []),
        }
        for code, label in SectionScheduleSlot.DAY_CHOICES
        if code != 'SUN' or slots_by_day.get('SUN')
    ]

    return render(request, 'enrollment/timetable.html', {
        'title_label': title_label,
        'day_columns': day_columns,
        'legacy_sections': legacy_sections,
        'is_teacher': is_teacher,
    })
