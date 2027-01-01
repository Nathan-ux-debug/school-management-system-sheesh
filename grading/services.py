import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from django.utils import timezone
from enrollment.models import Enrollment
from .models import Assessment, AssessmentCategory, Grade, GradingSystem

DEFAULT_SCALE = {
    'A': [90, 100],
    'B': [80, 89.99],
    'C': [70, 79.99],
    'D': [60, 69.99],
    'F': [0, 59.99],
}


def parse_grading_scale(scale_text):
    if not scale_text or not scale_text.strip():
        return DEFAULT_SCALE
    try:
        parsed = json.loads(scale_text)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, TypeError):
        pass
    return DEFAULT_SCALE


def letter_for_score(score, scale_text=''):
    if score is None:
        return '-'
    scale = parse_grading_scale(scale_text)
    val = float(score)
    for letter, bounds in scale.items():
        try:
            low, high = float(bounds[0]), float(bounds[1])
            if low <= val <= high:
                return letter
        except (TypeError, ValueError, IndexError):
            continue
    return 'A' if val >= 90 else 'B' if val >= 80 else 'C' if val >= 70 else 'D' if val >= 60 else 'F'


def compute_enrollment_grade(enrollment):
    """
    Calculate weighted running grade, category breakdown, letter grade, and pass/fail status
    for a given Enrollment.
    """
    section = enrollment.section
    gs = GradingSystem.objects.filter(section=section).first()
    grades_qs = Grade.objects.filter(enrollment=enrollment).select_related('assessment__category')
    grades_by_assessment = {g.assessment_id: g for g in grades_qs}

    if not gs:
        scored = [g for g in grades_qs if g.score is not None and g.assessment.max_points > 0]
        if not scored:
            return {'final_percentage': None, 'letter': '-', 'remarks': 'In Progress', 'categories': [], 'passing_grade': Decimal('75.00')}
        total_earned = sum(g.score for g in scored)
        total_max = sum(g.assessment.max_points for g in scored)
        pct = round((total_earned / total_max) * Decimal('100'), 2)
        return {
            'final_percentage': pct,
            'letter': letter_for_score(pct),
            'remarks': 'Passed' if pct >= Decimal('75.00') else 'Failed',
            'categories': [],
            'passing_grade': Decimal('75.00'),
        }

    categories = AssessmentCategory.objects.filter(grading_system=gs).prefetch_related('assessments')
    category_rows = []
    weighted_sum = Decimal('0')
    active_weight = Decimal('0')

    for cat in categories:
        cat_assessments = list(cat.assessments.all())
        earned = Decimal('0')
        possible = Decimal('0')
        for a in cat_assessments:
            g = grades_by_assessment.get(a.id)
            if g and g.score is not None and a.max_points > 0:
                score = g.score
                if g.is_late and gs.late_penalty_enabled:
                    penalty_factor = Decimal('1') - (gs.late_penalty_percentage / Decimal('100'))
                    score = max(Decimal('0'), score * penalty_factor)
                earned += score
                possible += a.max_points

        if possible > 0:
            cat_pct = (earned / possible) * Decimal('100')
            weighted_sum += cat_pct * (cat.weight / Decimal('100'))
            active_weight += cat.weight
            cat_pct_display = round(cat_pct, 2)
        else:
            cat_pct_display = None

        category_rows.append({
            'category': cat,
            'percentage': cat_pct_display,
            'earned': round(earned, 2),
            'possible': round(possible, 2),
        })

    if active_weight > 0:
        # Normalize across categories that already have graded assessments
        final_pct = round((weighted_sum / active_weight) * Decimal('100'), 2)
        letter = letter_for_score(final_pct, gs.grading_scale)
        remarks = 'Passed' if final_pct >= gs.passing_grade else 'Failed'
    else:
        final_pct = None
        letter = '-'
        remarks = 'In Progress'

    return {
        'final_percentage': final_pct,
        'letter': letter,
        'remarks': remarks,
        'categories': category_rows,
        'passing_grade': gs.passing_grade,
    }


def publish_section_final_grades(section):
    """Compute and store final_grade and remarks on all active/completed Enrollments of a section."""
    enrollments = Enrollment.objects.filter(section=section).exclude(status='dropped')
    updated = 0
    for enr in enrollments:
        result = compute_enrollment_grade(enr)
        if result['final_percentage'] is not None:
            enr.final_grade = result['final_percentage']
            enr.remarks = result['remarks']
            enr.save(update_fields=['final_grade', 'remarks'])
            updated += 1
    return updated


def compute_student_gpa(enrollments):
    """Compute simple unit-weighted 4.0 GPA from enrollments that have final_grade."""
    points_map = {'A': 4.0, 'B': 3.0, 'C': 2.0, 'D': 1.0, 'F': 0.0}
    total_units = 0
    total_quality_points = 0.0
    for enr in enrollments:
        if enr.final_grade is not None:
            letter = letter_for_score(enr.final_grade)
            units = enr.section.course.units
            total_units += units
            total_quality_points += points_map.get(letter, 0.0) * units
    return round(total_quality_points / total_units, 2) if total_units > 0 else None


def sync_score_to_gradebook(assessment, student_profile, score, max_points, is_late=False, feedback='', graded_by=None):
    """Scale and upsert an external LMS or Exam score into grading.Grade."""
    if assessment is None or student_profile is None or score is None:
        return None
    try:
        score_dec = Decimal(str(score))
        max_pts_dec = Decimal(str(max_points))
        target_max = Decimal(str(assessment.max_points))
    except (InvalidOperation, TypeError, ValueError):
        return None

    if max_pts_dec <= 0 or target_max <= 0:
        return None

    section = assessment.category.grading_system.section
    enrollment = Enrollment.objects.filter(
        student=student_profile,
        section=section,
    ).exclude(status='dropped').first()
    if enrollment is None:
        return None

    scaled_score = ((score_dec / max_pts_dec) * target_max).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    scaled_score = max(Decimal('0.00'), scaled_score)

    grade, _ = Grade.objects.update_or_create(
        assessment=assessment,
        enrollment=enrollment,
        defaults={
            'score': scaled_score,
            'is_late': bool(is_late),
            'feedback': feedback or '',
            'graded_by': graded_by,
            'graded_at': timezone.now(),
        },
    )
    return grade
