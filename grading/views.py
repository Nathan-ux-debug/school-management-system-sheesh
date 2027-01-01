import csv
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from accounts.decorators import role_required
from enrollment.models import Enrollment, Section
from finance.services import has_grades_hold
from .models import Assessment, AssessmentCategory, Grade, GradingSystem
from .services import compute_enrollment_grade, compute_student_gpa, publish_section_final_grades


def _csv_safe(val):
    if val is None:
        return ''
    if isinstance(val, str) and val.startswith(('=', '+', '-', '@', '\t', '\r')):
        return f"'{val}"
    return val


def _accessible_sections(user):
    if user.has_role('registrar', 'dept_head', 'system_admin', 'admin'):
        return Section.objects.filter(is_active=True).select_related('course', 'teacher__user')
    return user.teacher_profile.sections.filter(is_active=True).select_related('course')


@role_required('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def grading_teacher_home(request):
    sections = _accessible_sections(request.user)
    rows = []
    for sec in sections:
        gs = GradingSystem.objects.filter(section=sec).first()
        total_weight = gs.categories.aggregate(total=Sum('weight'))['total'] if gs else Decimal('0')
        rows.append({
            'section': sec,
            'grading_system': gs,
            'total_weight': total_weight or Decimal('0'),
        })
    return render(request, 'grading/teacher_home.html', {'section_rows': rows})


@role_required('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def grading_setup(request, section_id):
    sections = _accessible_sections(request.user)
    section = get_object_or_404(sections, pk=section_id)
    gs, _ = GradingSystem.objects.get_or_create(
        section=section,
        defaults={
            'passing_grade': Decimal('75.00'),
            'grading_scale': json.dumps({'A': [90, 100], 'B': [80, 89.99], 'C': [70, 79.99], 'D': [60, 69.99], 'F': [0, 59.99]}),
        },
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_settings':
            try:
                passing_grade = Decimal(request.POST.get('passing_grade', '75.00'))
                late_penalty_percentage = Decimal(request.POST.get('late_penalty_percentage', '10.00'))
                grading_scale = request.POST.get('grading_scale', '').strip()
                if not (Decimal('0') <= passing_grade <= Decimal('100')):
                    raise ValueError('Passing grade must be between 0 and 100.')
                if not (Decimal('0') <= late_penalty_percentage <= Decimal('100')):
                    raise ValueError('Late penalty percentage must be between 0 and 100.')
                if grading_scale:
                    parsed_scale = json.loads(grading_scale)
                    if not isinstance(parsed_scale, dict):
                        raise ValueError('Grading scale must be a JSON object.')
                gs.passing_grade = passing_grade
                gs.late_penalty_enabled = request.POST.get('late_penalty_enabled') == 'on'
                gs.late_penalty_percentage = late_penalty_percentage
                gs.grading_scale = grading_scale
                gs.save()
                messages.success(request, 'Grading settings updated.')
            except (InvalidOperation, ValueError) as exc:
                messages.error(request, f'Invalid grading settings: {exc}')
            return redirect('grading_setup', section_id=section.id)

        elif action == 'add_category':
            name = request.POST.get('name', '').strip()
            try:
                weight = Decimal(request.POST.get('weight', '0'))
                if not name or weight <= 0 or weight > 100:
                    raise ValueError('Invalid name or weight')
                existing_weight_sum = gs.categories.aggregate(total=Sum('weight'))['total'] or Decimal('0')
                if existing_weight_sum + weight > Decimal('100'):
                    raise ValueError(f'Total category weight cannot exceed 100% (currently {existing_weight_sum}%).')
                AssessmentCategory.objects.create(
                    grading_system=gs,
                    name=name,
                    weight=weight,
                    description=request.POST.get('description', '').strip(),
                )
                messages.success(request, f'Added category "{name}" ({weight}%).')
            except (InvalidOperation, ValueError) as exc:
                messages.error(request, f'Provide a valid category name and weight (1-100): {exc}')
            return redirect('grading_setup', section_id=section.id)

        elif action == 'delete_category':
            cat = get_object_or_404(AssessmentCategory, pk=request.POST.get('category_id'), grading_system=gs)
            cat.delete()
            messages.warning(request, f'Deleted category "{cat.name}".')
            return redirect('grading_setup', section_id=section.id)

        elif action == 'add_assessment':
            cat = get_object_or_404(AssessmentCategory, pk=request.POST.get('category_id'), grading_system=gs)
            title = request.POST.get('title', '').strip()
            due_str = request.POST.get('due_date', '').strip()
            due_dt = None
            if due_str:
                try:
                    due_dt = timezone.make_aware(datetime.strptime(due_str, '%Y-%m-%dT%H:%M'))
                except ValueError:
                    due_dt = None
            try:
                max_pts = Decimal(request.POST.get('max_points', '100'))
                if not title or max_pts <= 0:
                    raise ValueError('Invalid assessment')
                Assessment.objects.create(
                    category=cat,
                    title=title,
                    description=request.POST.get('description', '').strip(),
                    max_points=max_pts,
                    due_date=due_dt,
                    allow_late_submission=request.POST.get('allow_late_submission') == 'on',
                    is_published=request.POST.get('is_published') == 'on',
                    created_by=request.user,
                )
                messages.success(request, f'Assessment "{title}" created.')
            except (InvalidOperation, ValueError):
                messages.error(request, 'Enter a valid assessment title and positive max points.')
            return redirect('grading_setup', section_id=section.id)

    categories = gs.categories.prefetch_related('assessments').all()
    total_weight = sum((c.weight for c in categories), Decimal('0'))
    return render(request, 'grading/setup.html', {
        'section': section,
        'gs': gs,
        'categories': categories,
        'total_weight': total_weight,
    })


@role_required('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def gradebook(request, section_id):
    sections = _accessible_sections(request.user)
    section = get_object_or_404(sections, pk=section_id)
    gs = GradingSystem.objects.filter(section=section).first()
    assessments = list(Assessment.objects.filter(category__grading_system=gs).select_related('category').order_by('category__name', 'due_date', 'id')) if gs else []
    enrollments = list(Enrollment.objects.filter(section=section).exclude(status='dropped').select_related('student__user').order_by('student__user__last_name'))

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_grades':
            for enr in enrollments:
                for a in assessments:
                    raw = request.POST.get(f'score_{enr.id}_{a.id}', '').strip()
                    is_late = request.POST.get(f'late_{enr.id}_{a.id}') == 'on'
                    feedback = request.POST.get(f'feedback_{enr.id}_{a.id}', '').strip()
                    if raw == '':
                        continue
                    try:
                        val = Decimal(raw)
                        if val < 0:
                            val = Decimal('0')
                        if val > a.max_points:
                            val = a.max_points
                        Grade.objects.update_or_create(
                            assessment=a,
                            enrollment=enr,
                            defaults={
                                'score': val,
                                'is_late': is_late,
                                'feedback': feedback,
                                'graded_by': request.user,
                                'graded_at': timezone.now(),
                            },
                        )
                    except InvalidOperation:
                        continue
            messages.success(request, 'Grades saved.')
            return redirect('gradebook', section_id=section.id)

        elif action == 'publish_finals':
            count = publish_section_final_grades(section)
            messages.success(request, f'Published final grades for {count} student(s).')
            return redirect('gradebook', section_id=section.id)

    existing_grades = {
        (g.enrollment_id, g.assessment_id): g
        for g in Grade.objects.filter(enrollment__in=enrollments, assessment__in=assessments)
    }

    rows = []
    for enr in enrollments:
        cells = []
        for a in assessments:
            cells.append({'assessment': a, 'grade': existing_grades.get((enr.id, a.id))})
        summary = compute_enrollment_grade(enr)
        rows.append({'enrollment': enr, 'cells': cells, 'summary': summary})

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        safe_course = re.sub(r'[^A-Za-z0-9._-]', '_', section.course.course_code)
        safe_section = re.sub(r'[^A-Za-z0-9._-]', '_', section.section_code)
        response['Content-Disposition'] = f'attachment; filename="gradebook_{safe_course}_{safe_section}.csv"'
        writer = csv.writer(response)
        header = (
            ['Student ID', 'Student Name']
            + [_csv_safe(f'{a.title} ({a.max_points})') for a in assessments]
            + ['Weighted %', 'Letter', 'Remarks']
        )
        writer.writerow(header)
        for row in rows:
            enr = row['enrollment']
            scores = [
                _csv_safe(c['grade'].score if c['grade'] and c['grade'].score is not None else '')
                for c in row['cells']
            ]
            writer.writerow(
                [_csv_safe(enr.student.student_id), _csv_safe(enr.student.user.get_full_name())]
                + scores
                + [
                    _csv_safe(row['summary']['final_percentage'] if row['summary']['final_percentage'] is not None else ''),
                    _csv_safe(row['summary']['letter']),
                    _csv_safe(row['summary']['remarks']),
                ]
            )
        return response

    return render(request, 'grading/gradebook.html', {
        'section': section,
        'gs': gs,
        'assessments': assessments,
        'rows': rows,
    })


@role_required('student')
def student_grades(request):
    student = getattr(request.user, 'student_profile', None)
    if student is None:
        messages.warning(request, 'Student profile not found. Please contact the registrar.')
        return redirect('profile_settings')

    grades_blocked, grades_reason = has_grades_hold(student)
    if grades_blocked:
        if request.GET.get('export') == 'csv':
            messages.error(request, f'Transcript CSV export blocked by active account hold: {grades_reason}')
            return redirect('student_grades')
        return render(request, 'grading/student_grades.html', {
            'student': student,
            'course_reports': [],
            'gpa': None,
            'grades_blocked': True,
            'grades_reason': grades_reason,
        })

    enrollments = list(
        Enrollment.objects.filter(student=student).exclude(status='dropped')
        .select_related('section__course', 'section__teacher__user')
        .order_by('-section__school_year', '-section__semester', 'section__course__course_code')
    )

    course_reports = []
    for enr in enrollments:
        grades = Grade.objects.filter(
            enrollment=enr,
            assessment__is_published=True,
        ).select_related('assessment__category').order_by('assessment__category__name', 'assessment__due_date')
        summary = compute_enrollment_grade(enr)
        course_reports.append({
            'enrollment': enr,
            'grades': grades,
            'summary': summary,
        })

    gpa = compute_student_gpa(enrollments)

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        safe_student_id = re.sub(r'[^A-Za-z0-9._-]', '_', student.student_id)
        response['Content-Disposition'] = f'attachment; filename="transcript_{safe_student_id}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Term', 'Course Code', 'Course Name', 'Units', 'Computed %', 'Final Grade', 'Letter', 'Remarks'])
        for item in course_reports:
            e = item['enrollment']
            s = item['summary']
            writer.writerow([
                _csv_safe(f'{e.section.school_year} Sem {e.section.semester}'),
                _csv_safe(e.section.course.course_code),
                _csv_safe(e.section.course.course_name),
                _csv_safe(e.section.course.units),
                _csv_safe(s['final_percentage'] if s['final_percentage'] is not None else ''),
                _csv_safe(e.final_grade if e.final_grade is not None else ''),
                _csv_safe(s['letter']),
                _csv_safe(e.remarks or s['remarks']),
            ])
        return response

    return render(request, 'grading/student_grades.html', {
        'student': student,
        'course_reports': course_reports,
        'gpa': gpa,
        'grades_blocked': False,
        'grades_reason': grades_reason,
    })
