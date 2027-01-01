from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import StudentProfile, TeacherProfile, User
from enrollment.models import Course, Enrollment, Section
from exams.models import Exam, ExamAttempt, Question, QuestionOption


class ExamWorkflowTests(TestCase):
    def setUp(self):
        self.teacher_user = User.objects.create_user(username='t_ex', password='Password123!', user_type='teacher')
        self.teacher = TeacherProfile.objects.create(
            user=self.teacher_user, employee_id='T-EX', department='CS', specialization='Security', hire_date=timezone.localdate()
        )
        self.student_user = User.objects.create_user(username='s_ex', password='Password123!', user_type='student')
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_id='2026-900', program='BS CS', year_level=3, semester=1, enrollment_date=timezone.localdate()
        )
        course = Course.objects.create(course_code='CS301', course_name='Security', units=3, department='CS')
        self.section = Section.objects.create(
            course=course, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MWF 2:00-3:00', max_students=30,
        )
        Enrollment.objects.create(student=self.student, section=self.section, status='enrolled')

    def test_build_publish_take_and_autograde_exam(self):
        self.client.force_login(self.teacher_user)
        now = timezone.now()
        self.client.post(reverse('exam_list'), {
            'section_id': self.section.id,
            'title': 'Midterm Quiz',
            'exam_type': 'quiz',
            'start_time': (now - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'),
            'end_time': (now + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M'),
            'duration_minutes': '30',
            'passing_score': '70',
            'show_results_immediately': 'on',
            'allow_review': 'on',
            'prevent_tab_switch': 'on',
        })
        exam = Exam.objects.get(title='Midterm Quiz')
        builder_url = reverse('exam_builder', args=[exam.id])

        # Add MCQ + Essay
        self.client.post(builder_url, {
            'action': 'add_question',
            'question_type': 'multiple_choice',
            'points': '5',
            'question_text': 'Which protocol is encrypted?',
            'correct_option': '2',
            'option_1': 'HTTP',
            'option_2': 'HTTPS',
            'option_3': 'FTP',
        })
        self.client.post(builder_url, {
            'action': 'add_question',
            'question_type': 'essay',
            'points': '5',
            'question_text': 'Explain least privilege.',
        })
        self.client.post(builder_url, {'action': 'toggle_publish'})
        exam.refresh_from_db()
        self.assertTrue(exam.is_published)
        self.assertEqual(exam.total_points, Decimal('10.00'))

        # Student takes exam
        self.client.force_login(self.student_user)
        mcq = Question.objects.get(exam=exam, question_type='multiple_choice')
        essay = Question.objects.get(exam=exam, question_type='essay')
        correct_opt = QuestionOption.objects.get(question=mcq, is_correct=True)

        self.client.get(reverse('take_exam', args=[exam.id]))
        resp = self.client.post(reverse('take_exam', args=[exam.id]), {
            f'q_{mcq.id}': str(correct_opt.id),
            f'q_{essay.id}': 'Users get only minimal access required.',
            'tab_switches': '1',
        })
        attempt = ExamAttempt.objects.get(exam=exam, student=self.student_user)
        self.assertRedirects(resp, reverse('exam_result', args=[attempt.id]))
        self.assertEqual(attempt.status, 'submitted')  # essay still awaits manual grading
        self.assertEqual(attempt.score, Decimal('5.00'))
        self.assertEqual(attempt.tab_switches, 1)

        # Teacher grades essay -> transitions to graded 10/10
        self.client.force_login(self.teacher_user)
        essay_ans = attempt.answers.get(question=essay)
        self.client.post(builder_url, {
            'action': 'grade_attempt',
            'attempt_id': attempt.id,
            f'pts_{essay_ans.id}': '5',
            f'fb_{essay_ans.id}': 'Exact definition.',
        })
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, 'graded')
        self.assertEqual(attempt.score, Decimal('10.00'))
        self.assertEqual(attempt.percentage, Decimal('100.00'))

    def test_expired_exam_post_rejected_and_malformed_inputs_handled(self):
        now = timezone.now()
        exam = Exam.objects.create(
            section=self.section,
            title='Timed Quiz',
            exam_type='quiz',
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(hours=2),
            duration_minutes=10,
            total_points=Decimal('5.00'),
            is_published=True,
            created_by=self.teacher_user,
        )
        mcq = Question.objects.create(
            exam=exam, question_text='1+1?', question_type='multiple_choice', points=Decimal('5.00'), order=1
        )
        QuestionOption.objects.create(question=mcq, option_text='2', is_correct=True, order=1)

        self.client.force_login(self.student_user)
        self.client.get(reverse('take_exam', args=[exam.id]))
        attempt = ExamAttempt.objects.get(exam=exam, student=self.student_user)
        ExamAttempt.objects.filter(pk=attempt.pk).update(started_at=now - timedelta(minutes=15))

        resp = self.client.post(reverse('take_exam', args=[exam.id]), {
            f'q_{mcq.id}': 'not-an-id',
            'tab_switches': 'abc',
        })
        self.assertRedirects(resp, reverse('exam_list'))
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, 'in_progress')
        self.assertFalse(attempt.answers.exists())

        ExamAttempt.objects.filter(pk=attempt.pk).update(started_at=timezone.now())
        resp_ok = self.client.post(reverse('take_exam', args=[exam.id]), {
            f'q_{mcq.id}': 'invalid_opt',
            'tab_switches': 'not_int',
        })
        self.assertRedirects(resp_ok, reverse('exam_result', args=[attempt.id]))
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, 'graded')
        self.assertEqual(attempt.tab_switches, 0)
        self.assertIsNone(attempt.answers.get(question=mcq).selected_option)
        self.assertEqual(attempt.score, Decimal('0.00'))
