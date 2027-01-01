import random
from datetime import datetime
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from accounts.decorators import role_required
from enrollment.models import Enrollment, Section
from grading.models import Assessment
from grading.services import sync_score_to_gradebook
from .models import Answer, Exam, ExamAttempt, Question, QuestionOption


def _teacher_sections(user):
    if user.has_role('registrar', 'dept_head', 'system_admin', 'admin'):
        return Section.objects.filter(is_active=True).select_related('course', 'teacher__user')
    return user.teacher_profile.sections.filter(is_active=True).select_related('course')


def _can_manage_exam(user, exam):
    return (
        user.has_role('registrar', 'dept_head', 'system_admin', 'admin')
        or (user.user_type == 'teacher' and exam.section.teacher and exam.section.teacher.user_id == user.id)
    )


def _score_attempt(attempt, graded_by=None):
    """Recalculate attempt score/percentage and update status based on whether manual grading remains."""
    questions = list(attempt.exam.questions.all())
    answers = {a.question_id: a for a in attempt.answers.select_related('selected_option')}
    total_possible = sum((q.points for q in questions), Decimal('0'))
    earned = Decimal('0')
    needs_manual = False

    for q in questions:
        ans = answers.get(q.id)
        if q.question_type in ('multiple_choice', 'true_false'):
            if ans and ans.selected_option and ans.selected_option.is_correct:
                ans.is_correct = True
                ans.points_earned = q.points
                earned += q.points
            elif ans:
                ans.is_correct = False
                ans.points_earned = Decimal('0')
            if ans:
                ans.save(update_fields=['is_correct', 'points_earned'])
        else:
            if ans and ans.points_earned is not None:
                earned += ans.points_earned
            else:
                needs_manual = True

    attempt.score = earned
    attempt.percentage = round((earned / total_possible) * Decimal('100'), 2) if total_possible > 0 else Decimal('0')
    attempt.status = 'submitted' if needs_manual else 'graded'
    attempt.save(update_fields=['score', 'percentage', 'status'])

    if not needs_manual:
        sync_score_to_gradebook(
            assessment=attempt.exam.assessment,
            student_profile=getattr(attempt.student, 'student_profile', None),
            score=attempt.score,
            max_points=total_possible,
            is_late=False,
            feedback='',
            graded_by=graded_by,
        )


@login_required
def exam_list(request):
    """List exams for students (enrolled sections) or teachers/admins."""
    if request.user.user_type == 'student':
        student = request.user.student_profile
        enrolled_sections = Section.objects.filter(
            enrollments__student=student,
            enrollments__status='enrolled',
        ).distinct()
        exams = Exam.objects.filter(section__in=enrolled_sections, is_published=True).select_related('section__course')
        attempts = {a.exam_id: a for a in ExamAttempt.objects.filter(student=request.user, exam__in=exams)}
        exam_rows = [{'exam': ex, 'attempt': attempts.get(ex.id)} for ex in exams]
        return render(request, 'exams/exam_list.html', {'is_teacher': False, 'exam_rows': exam_rows})

    if not request.user.has_role('teacher', 'registrar', 'dept_head', 'system_admin', 'admin'):
        messages.error(request, 'Access restricted.')
        return redirect('dashboard_redirect')

    sections = _teacher_sections(request.user)
    if request.method == 'POST':
        section = get_object_or_404(sections, pk=request.POST.get('section_id'))
        title = request.POST.get('title', '').strip()
        try:
            start_dt = timezone.make_aware(datetime.strptime(request.POST.get('start_time'), '%Y-%m-%dT%H:%M'))
            end_dt = timezone.make_aware(datetime.strptime(request.POST.get('end_time'), '%Y-%m-%dT%H:%M'))
            duration = int(request.POST.get('duration_minutes', '60'))
            passing = Decimal(request.POST.get('passing_score', '75.00'))
            if not title or end_dt <= start_dt or duration <= 0:
                raise ValueError('Invalid timing')
            assessment_id = request.POST.get('assessment_id', '').strip()
            assessment = (
                Assessment.objects.filter(
                    pk=assessment_id,
                    category__grading_system__section=section,
                ).first()
                if assessment_id.isdigit()
                else None
            )
            exam = Exam.objects.create(
                section=section,
                title=title,
                description=request.POST.get('description', '').strip(),
                exam_type=request.POST.get('exam_type', 'quiz'),
                start_time=start_dt,
                end_time=end_dt,
                duration_minutes=duration,
                passing_score=passing,
                assessment=assessment,
                shuffle_questions=request.POST.get('shuffle_questions') == 'on',
                shuffle_options=request.POST.get('shuffle_options') == 'on',
                show_results_immediately=request.POST.get('show_results_immediately') == 'on',
                allow_review=request.POST.get('allow_review') == 'on',
                prevent_tab_switch=request.POST.get('prevent_tab_switch') == 'on',
                is_published=False,
                created_by=request.user,
            )
            messages.success(request, f'Exam "{exam.title}" created. Add questions below.')
            return redirect('exam_builder', exam_id=exam.id)
        except (ValueError, TypeError, InvalidOperation):
            messages.error(request, 'Provide valid exam title, start/end times (end after start), and duration.')

    exams = Exam.objects.filter(section__in=sections).select_related('section__course', 'assessment')
    assessments = Assessment.objects.filter(
        category__grading_system__section__in=sections
    ).select_related('category__grading_system__section')
    return render(request, 'exams/exam_list.html', {
        'is_teacher': True,
        'sections': sections,
        'exams': exams,
        'assessments': assessments,
    })


@role_required('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def exam_builder(request, exam_id):
    exam = get_object_or_404(Exam.objects.select_related('section__course'), pk=exam_id)
    if not _can_manage_exam(request.user, exam):
        messages.error(request, 'You do not have permission to edit this exam.')
        return redirect('exam_list')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'toggle_publish':
            exam.is_published = not exam.is_published
            exam.save(update_fields=['is_published'])
            messages.success(request, f'Exam is now {"Published" if exam.is_published else "Unpublished"}.')
            return redirect('exam_builder', exam_id=exam.id)

        elif action == 'link_assessment':
            assessment_id = request.POST.get('assessment_id', '').strip()
            exam.assessment = (
                Assessment.objects.filter(
                    pk=assessment_id,
                    category__grading_system__section=exam.section,
                ).first()
                if assessment_id.isdigit()
                else None
            )
            exam.save(update_fields=['assessment'])
            messages.success(request, 'Gradebook assessment link updated.')
            return redirect('exam_builder', exam_id=exam.id)

        elif action == 'add_question':
            q_text = request.POST.get('question_text', '').strip()
            q_type = request.POST.get('question_type', 'multiple_choice')
            try:
                pts = Decimal(request.POST.get('points', '1'))
                if not q_text or pts <= 0:
                    raise ValueError('Invalid question')
                order = exam.questions.count() + 1
                q = Question.objects.create(
                    exam=exam,
                    question_text=q_text,
                    question_type=q_type,
                    points=pts,
                    order=order,
                )
                if q_type == 'multiple_choice':
                    correct_idx = request.POST.get('correct_option', '1')
                    for idx in range(1, 5):
                        opt_text = request.POST.get(f'option_{idx}', '').strip()
                        if opt_text:
                            QuestionOption.objects.create(
                                question=q,
                                option_text=opt_text,
                                is_correct=(str(idx) == correct_idx),
                                order=idx,
                            )
                elif q_type == 'true_false':
                    tf_correct = request.POST.get('tf_correct', 'True')
                    QuestionOption.objects.create(question=q, option_text='True', is_correct=(tf_correct == 'True'), order=1)
                    QuestionOption.objects.create(question=q, option_text='False', is_correct=(tf_correct == 'False'), order=2)

                total_pts = sum((item.points for item in exam.questions.all()), Decimal('0'))
                exam.total_points = total_pts
                exam.save(update_fields=['total_points'])
                messages.success(request, f'Question {order} added.')
            except (ValueError, InvalidOperation):
                messages.error(request, 'Enter valid question text and positive points.')
            return redirect('exam_builder', exam_id=exam.id)

        elif action == 'grade_attempt':
            attempt = get_object_or_404(ExamAttempt, pk=request.POST.get('attempt_id'), exam=exam)
            for ans in attempt.answers.select_related('question'):
                if ans.question.question_type in ('essay', 'fill_blank'):
                    raw = request.POST.get(f'pts_{ans.id}', '').strip()
                    if raw != '':
                        try:
                            val = max(Decimal('0'), min(Decimal(raw), ans.question.points))
                            ans.points_earned = val
                            ans.is_correct = val >= (ans.question.points / Decimal('2'))
                            ans.feedback = request.POST.get(f'fb_{ans.id}', '').strip()
                            ans.save()
                        except InvalidOperation:
                            continue
            _score_attempt(attempt, graded_by=request.user)
            messages.success(request, f'Graded attempt for {attempt.student.get_full_name()}.')
            return redirect('exam_builder', exam_id=exam.id)

    questions = exam.questions.prefetch_related('options').all()
    attempts = exam.attempts.select_related('student').prefetch_related('answers__question').order_by('-submitted_at')
    section_assessments = Assessment.objects.filter(
        category__grading_system__section=exam.section
    ).select_related('category')
    return render(request, 'exams/exam_builder.html', {
        'exam': exam,
        'questions': questions,
        'attempts': attempts,
        'section_assessments': section_assessments,
    })


@role_required('student')
def take_exam(request, exam_id):
    exam = get_object_or_404(Exam.objects.select_related('section__course'), pk=exam_id, is_published=True)
    enrolled = Enrollment.objects.filter(
        student=request.user.student_profile,
        section=exam.section,
        status='enrolled',
    ).exists()
    if not enrolled:
        messages.error(request, 'You are not enrolled in this exam section.')
        return redirect('exam_list')

    existing = ExamAttempt.objects.filter(exam=exam, student=request.user).first()
    if existing and existing.status in ('submitted', 'graded'):
        return redirect('exam_result', attempt_id=existing.id)

    if not exam.is_active():
        messages.error(request, 'This exam is not currently open.')
        return redirect('exam_list')

    attempt, _ = ExamAttempt.objects.get_or_create(exam=exam, student=request.user)
    elapsed_sec = int((timezone.now() - attempt.started_at).total_seconds())
    remaining_sec = max(0, exam.duration_minutes * 60 - elapsed_sec)

    if request.method == 'POST':
        if elapsed_sec > exam.duration_minutes * 60 and remaining_sec == 0:
            messages.error(request, 'Exam time has expired.')
            return redirect('exam_list')

        try:
            tab_switches = int(request.POST.get('tab_switches') or 0)
        except (ValueError, TypeError):
            tab_switches = 0
        if tab_switches > 0:
            attempt.tab_switches = max(attempt.tab_switches, tab_switches)
            attempt.suspicious_activity_log = f'Recorded {attempt.tab_switches} tab switch(es) during attempt.'

        for q in exam.questions.all():
            if q.question_type in ('multiple_choice', 'true_false'):
                opt_id = request.POST.get(f'q_{q.id}')
                selected = (
                    QuestionOption.objects.filter(pk=int(opt_id), question=q).first()
                    if opt_id and str(opt_id).isdigit()
                    else None
                )
                Answer.objects.update_or_create(
                    attempt=attempt,
                    question=q,
                    defaults={'selected_option': selected},
                )
            else:
                txt = request.POST.get(f'q_{q.id}', '').strip()
                Answer.objects.update_or_create(
                    attempt=attempt,
                    question=q,
                    defaults={'text_answer': txt},
                )

        attempt.submitted_at = timezone.now()
        attempt.time_spent_minutes = max(1, int((attempt.submitted_at - attempt.started_at).total_seconds() // 60))
        attempt.save(update_fields=['tab_switches', 'suspicious_activity_log', 'submitted_at', 'time_spent_minutes'])
        _score_attempt(attempt)
        messages.success(request, 'Exam submitted successfully.')
        return redirect('exam_result', attempt_id=attempt.id)

    questions = list(exam.questions.prefetch_related('options').all())
    if exam.shuffle_questions:
        rng = random.Random(f'{attempt.id}-q')
        rng.shuffle(questions)

    question_items = []
    for q in questions:
        opts = list(q.options.all())
        if exam.shuffle_options and opts:
            rng = random.Random(f'{attempt.id}-{q.id}')
            rng.shuffle(opts)
        question_items.append({'question': q, 'options': opts})

    return render(request, 'exams/take_exam.html', {
        'exam': exam,
        'attempt': attempt,
        'question_items': question_items,
        'remaining_sec': remaining_sec,
    })


@login_required
def exam_result(request, attempt_id):
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam__section__course', 'student'),
        pk=attempt_id,
    )
    if request.user.id != attempt.student_id and not _can_manage_exam(request.user, attempt.exam):
        messages.error(request, 'You do not have permission to view this attempt.')
        return redirect('exam_list')

    answers = attempt.answers.select_related('question', 'selected_option').order_by('question__order')
    show_score = attempt.exam.show_results_immediately or attempt.status == 'graded' or _can_manage_exam(request.user, attempt.exam)
    return render(request, 'exams/exam_result.html', {
        'attempt': attempt,
        'answers': answers,
        'show_score': show_score,
        'can_review': attempt.exam.allow_review or _can_manage_exam(request.user, attempt.exam),
    })
