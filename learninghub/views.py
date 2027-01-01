from datetime import datetime
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from enrollment.models import Enrollment, Section
from grading.models import Assessment
from grading.services import sync_score_to_gradebook
from .models import Assignment, Comment, Discussion, Material, MaterialView, Submission


def _user_sections(user):
    if user.user_type == 'student':
        return Section.objects.filter(
            enrollments__student=user.student_profile,
            enrollments__status='enrolled',
            is_active=True,
        ).select_related('course', 'teacher__user').distinct()
    if user.user_type == 'teacher':
        return user.teacher_profile.sections.filter(is_active=True).select_related('course')
    if user.has_role('registrar', 'dept_head', 'system_admin', 'admin'):
        return Section.objects.filter(is_active=True).select_related('course', 'teacher__user')
    return Section.objects.none()


def _can_manage_section(user, section):
    return (
        user.has_role('registrar', 'dept_head', 'system_admin', 'admin')
        or (user.user_type == 'teacher' and section.teacher and section.teacher.user_id == user.id)
    )


@login_required
def learning_home(request):
    sections = _user_sections(request.user)
    return render(request, 'learninghub/home.html', {'sections': sections})


@login_required
def section_hub(request, section_id):
    sections = _user_sections(request.user)
    section = get_object_or_404(sections, pk=section_id)
    is_teacher = _can_manage_section(request.user, section)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_material' and is_teacher:
            title = request.POST.get('title', '').strip()
            if title:
                week_raw = request.POST.get('week_number', '').strip()
                Material.objects.create(
                    section=section,
                    title=title,
                    description=request.POST.get('description', '').strip(),
                    material_type=request.POST.get('material_type', 'document'),
                    file=request.FILES.get('file'),
                    external_link=request.POST.get('external_link', '').strip(),
                    week_number=int(week_raw) if week_raw.isdigit() else None,
                    topic=request.POST.get('topic', '').strip(),
                    is_published=request.POST.get('is_published') == 'on',
                    uploaded_by=request.user,
                )
                messages.success(request, f'Material "{title}" posted.')
            return redirect('section_hub', section_id=section.id)

        elif action == 'add_assignment' and is_teacher:
            title = request.POST.get('title', '').strip()
            due_str = request.POST.get('due_date', '').strip()
            try:
                due_dt = timezone.make_aware(datetime.strptime(due_str, '%Y-%m-%dT%H:%M'))
                max_pts = Decimal(request.POST.get('max_points', '100'))
                if not title or max_pts <= 0:
                    raise ValueError('Invalid assignment')
                assessment_id = request.POST.get('assessment_id', '').strip()
                assessment = (
                    Assessment.objects.filter(
                        pk=assessment_id,
                        category__grading_system__section=section,
                    ).first()
                    if assessment_id.isdigit()
                    else None
                )
                Assignment.objects.create(
                    section=section,
                    title=title,
                    description=request.POST.get('description', '').strip(),
                    instructions=request.POST.get('instructions', '').strip(),
                    attachment=request.FILES.get('attachment'),
                    due_date=due_dt,
                    allow_late=request.POST.get('allow_late') == 'on',
                    max_points=max_pts,
                    assessment=assessment,
                    created_by=request.user,
                )
                messages.success(request, f'Assignment "{title}" created.')
            except (ValueError, InvalidOperation):
                messages.error(request, 'Provide valid assignment title, due date, and max points.')
            return redirect('section_hub', section_id=section.id)

        elif action == 'submit_assignment' and request.user.user_type == 'student':
            assignment = get_object_or_404(Assignment, pk=request.POST.get('assignment_id'), section=section)
            now = timezone.now()
            is_late = now > assignment.due_date
            if is_late and not assignment.allow_late:
                messages.error(request, 'Late submissions are closed for this assignment.')
                return redirect('section_hub', section_id=section.id)

            file_obj = request.FILES.get('submission_file')
            text_val = request.POST.get('submission_text', '').strip()
            if not file_obj and not text_val:
                messages.error(request, 'Please upload a file or enter submission text.')
                return redirect('section_hub', section_id=section.id)

            submission, created = Submission.objects.get_or_create(
                assignment=assignment,
                student=request.user,
                defaults={
                    'submission_file': file_obj if file_obj else '',
                    'submission_text': text_val,
                    'is_late': is_late,
                },
            )
            if not created:
                if file_obj:
                    submission.submission_file = file_obj
                submission.submission_text = text_val
                submission.is_late = is_late
                submission.status = 'submitted'
                submission.save()
            messages.success(request, f'Submission saved for "{assignment.title}".')
            return redirect('section_hub', section_id=section.id)

        elif action == 'grade_submission' and is_teacher:
            submission = get_object_or_404(Submission, pk=request.POST.get('submission_id'), assignment__section=section)
            try:
                score = Decimal(request.POST.get('score', '0'))
                submission.score = max(Decimal('0'), min(score, submission.assignment.max_points))
                submission.feedback = request.POST.get('feedback', '').strip()
                submission.status = 'graded'
                submission.graded_by = request.user
                submission.graded_at = timezone.now()
                submission.save()
                sync_score_to_gradebook(
                    assessment=submission.assignment.assessment,
                    student_profile=getattr(submission.student, 'student_profile', None),
                    score=submission.score,
                    max_points=submission.assignment.max_points,
                    is_late=submission.is_late,
                    feedback=submission.feedback,
                    graded_by=request.user,
                )
                messages.success(request, f'Graded submission by {submission.student.get_full_name()}.')
            except InvalidOperation:
                messages.error(request, 'Enter a valid numeric score.')
            return redirect('section_hub', section_id=section.id)

        elif action == 'add_discussion':
            title = request.POST.get('title', '').strip()
            content = request.POST.get('content', '').strip()
            if title and content:
                Discussion.objects.create(
                    section=section,
                    title=title,
                    content=content,
                    author=request.user,
                    is_pinned=is_teacher and request.POST.get('is_pinned') == 'on',
                )
                messages.success(request, 'Discussion posted.')
            return redirect('section_hub', section_id=section.id)

        elif action == 'add_comment':
            discussion = get_object_or_404(Discussion, pk=request.POST.get('discussion_id'), section=section)
            content = request.POST.get('content', '').strip()
            if content:
                Comment.objects.create(discussion=discussion, author=request.user, content=content)
                messages.success(request, 'Reply added.')
            return redirect('section_hub', section_id=section.id)

        elif action == 'toggle_pin' and is_teacher:
            discussion = get_object_or_404(Discussion, pk=request.POST.get('discussion_id'), section=section)
            discussion.is_pinned = not discussion.is_pinned
            discussion.save(update_fields=['is_pinned'])
            return redirect('section_hub', section_id=section.id)

    materials = section.materials.all() if is_teacher else section.materials.filter(is_published=True)
    assignments = section.assignments.select_related('assessment').prefetch_related('submissions__student').all()
    discussions = section.discussions.select_related('author').prefetch_related('comments__author').all()
    section_assessments = (
        Assessment.objects.filter(category__grading_system__section=section).select_related('category')
        if is_teacher
        else Assessment.objects.none()
    )

    student_submissions = {}
    viewed_material_ids = set()
    if request.user.user_type == 'student':
        student_submissions = {
            s.assignment_id: s
            for s in Submission.objects.filter(assignment__section=section, student=request.user)
        }
        viewed_material_ids = set(
            MaterialView.objects.filter(material__section=section, student=request.user).values_list('material_id', flat=True)
        )

    assignment_rows = []
    for a in assignments:
        assignment_rows.append({
            'assignment': a,
            'my_submission': student_submissions.get(a.id),
            'all_submissions': a.submissions.select_related('student').all() if is_teacher else [],
        })

    return render(request, 'learninghub/section_hub.html', {
        'section': section,
        'is_teacher': is_teacher,
        'materials': materials,
        'viewed_material_ids': viewed_material_ids,
        'assignment_rows': assignment_rows,
        'discussions': discussions,
        'section_assessments': section_assessments,
    })


@login_required
def open_material(request, material_id):
    """Record MaterialView for students and redirect to file or external link."""
    sections = _user_sections(request.user)
    qs = Material.objects.filter(section__in=sections)
    if not (
        request.user.user_type == 'teacher'
        or request.user.has_role('registrar', 'dept_head', 'system_admin', 'admin')
    ):
        qs = qs.filter(is_published=True)
    material = get_object_or_404(qs, pk=material_id)
    if request.user.user_type == 'student':
        MaterialView.objects.get_or_create(material=material, student=request.user)

    if material.external_link:
        link = material.external_link.strip()
        if link.lower().startswith(('http://', 'https://')):
            return redirect(link)
        messages.info(request, 'Material external link must use http:// or https://.')
        return redirect('section_hub', section_id=material.section_id)
    if material.file:
        return redirect(material.file.url)
    messages.info(request, f'"{material.title}": {material.description or "No attachment provided."}')
    return redirect('section_hub', section_id=material.section_id)
