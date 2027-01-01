from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import StudentProfile, TeacherProfile, User
from enrollment.models import Course, Enrollment, Section
from exams.models import Answer, Exam, ExamAttempt, Question, QuestionOption
from exams.views import _score_attempt
from finance.models import AccountHold
from grading.models import Assessment, AssessmentCategory, Grade, GradingSystem
from grading.services import compute_enrollment_grade, sync_score_to_gradebook
from learninghub.models import Assignment, Submission


class GradingTests(TestCase):
    def setUp(self):
        self.teacher_user = User.objects.create_user(username='t_grd', password='Password123!', user_type='teacher')
        self.teacher = TeacherProfile.objects.create(
            user=self.teacher_user, employee_id='T-GRD', department='CS', specialization='DB', hire_date=timezone.localdate()
        )
        self.student_user = User.objects.create_user(username='s_grd', password='Password123!', user_type='student')
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_id='2026-700', program='BS CS', year_level=2, semester=1, enrollment_date=timezone.localdate()
        )
        course = Course.objects.create(course_code='CS201', course_name='Databases', units=3, department='CS')
        self.section = Section.objects.create(
            course=course, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='TTH 1:00-2:30', max_students=30,
        )
        self.enrollment = Enrollment.objects.create(student=self.student, section=self.section, status='enrolled')

        self.gs = GradingSystem.objects.create(
            section=self.section, passing_grade=Decimal('75.00'),
            late_penalty_enabled=True, late_penalty_percentage=Decimal('10.00'),
        )
        self.cat_quiz = AssessmentCategory.objects.create(grading_system=self.gs, name='Quizzes', weight=Decimal('40.00'))
        self.cat_exam = AssessmentCategory.objects.create(grading_system=self.gs, name='Exams', weight=Decimal('60.00'))
        self.q1 = Assessment.objects.create(category=self.cat_quiz, title='Quiz 1', max_points=Decimal('50.00'), is_published=True)
        self.e1 = Assessment.objects.create(category=self.cat_exam, title='Final', max_points=Decimal('100.00'), is_published=True)

    def test_weighted_grade_late_penalty_and_publish(self):
        # Quiz 1: 50/50 but late -> 10% penalty -> 45/50 = 90% (weight 40%)
        # Final: 80/100 on time -> 80% (weight 60%)
        # Weighted total: 90*0.4 + 80*0.6 = 36 + 48 = 84.00% (B, Passed)
        self.client.force_login(self.teacher_user)
        self.client.post(reverse('gradebook', args=[self.section.id]), {
            'action': 'save_grades',
            f'score_{self.enrollment.id}_{self.q1.id}': '50',
            f'late_{self.enrollment.id}_{self.q1.id}': 'on',
            f'feedback_{self.enrollment.id}_{self.q1.id}': 'Late submission',
            f'score_{self.enrollment.id}_{self.e1.id}': '80',
            f'feedback_{self.enrollment.id}_{self.e1.id}': 'Good work',
        })
        summary = compute_enrollment_grade(self.enrollment)
        self.assertEqual(summary['final_percentage'], Decimal('84.00'))
        self.assertEqual(summary['letter'], 'B')
        self.assertEqual(summary['remarks'], 'Passed')

        self.client.post(reverse('gradebook', args=[self.section.id]), {'action': 'publish_finals'})
        self.enrollment.refresh_from_db()
        self.assertEqual(self.enrollment.final_grade, Decimal('84.00'))
        self.assertEqual(self.enrollment.remarks, 'Passed')

        # Student transcript view & CSV
        self.client.force_login(self.student_user)
        resp = self.client.get(reverse('student_grades'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '84.00%')
        csv_resp = self.client.get(reverse('student_grades') + '?export=csv')
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('CS201', csv_resp.content.decode())

    def test_assignment_sync_proportional_scaling(self):
        target_assessment = Assessment.objects.create(
            category=self.cat_quiz,
            title='Lab 1',
            max_points=Decimal('100.00'),
            is_published=True,
        )
        assignment = Assignment.objects.create(
            section=self.section,
            title='Lab 1 LMS',
            description='Complete lab',
            due_date=timezone.now() + timedelta(days=2),
            max_points=Decimal('50.00'),
            assessment=target_assessment,
            created_by=self.teacher_user,
        )
        submission = Submission.objects.create(
            assignment=assignment,
            student=self.student_user,
            submission_text='My solution',
            is_late=True,
        )
        self.client.force_login(self.teacher_user)
        resp = self.client.post(reverse('section_hub', args=[self.section.id]), {
            'action': 'grade_submission',
            'submission_id': submission.id,
            'score': '45',
            'feedback': 'Well done',
        })
        self.assertEqual(resp.status_code, 302)
        grade = Grade.objects.get(assessment=target_assessment, enrollment=self.enrollment)
        self.assertEqual(grade.score, Decimal('90.00'))
        self.assertTrue(grade.is_late)
        self.assertEqual(grade.feedback, 'Well done')
        self.assertEqual(grade.graded_by, self.teacher_user)

    def test_exam_sync_auto_and_manual_grading(self):
        target_assessment = Assessment.objects.create(
            category=self.cat_exam,
            title='Midterm Synced',
            max_points=Decimal('100.00'),
            is_published=True,
        )
        now = timezone.now()
        exam = Exam.objects.create(
            section=self.section,
            title='Midterm Online',
            exam_type='midterm',
            start_time=now - timedelta(hours=1),
            end_time=now + timedelta(hours=1),
            duration_minutes=60,
            total_points=Decimal('20.00'),
            assessment=target_assessment,
            is_published=True,
            created_by=self.teacher_user,
        )
        q_mcq = Question.objects.create(
            exam=exam, question_text='2+2?', question_type='multiple_choice', points=Decimal('10.00'), order=1
        )
        opt_ok = QuestionOption.objects.create(question=q_mcq, option_text='4', is_correct=True, order=1)
        QuestionOption.objects.create(question=q_mcq, option_text='5', is_correct=False, order=2)
        q_essay = Question.objects.create(
            exam=exam, question_text='Explain SQL joins.', question_type='essay', points=Decimal('10.00'), order=2
        )

        attempt = ExamAttempt.objects.create(exam=exam, student=self.student_user, status='submitted')
        Answer.objects.create(attempt=attempt, question=q_mcq, selected_option=opt_ok)
        essay_ans = Answer.objects.create(attempt=attempt, question=q_essay, text_answer='INNER JOIN matches rows.')

        _score_attempt(attempt)
        self.assertFalse(Grade.objects.filter(assessment=target_assessment, enrollment=self.enrollment).exists())

        self.client.force_login(self.teacher_user)
        resp = self.client.post(reverse('exam_builder', args=[exam.id]), {
            'action': 'grade_attempt',
            'attempt_id': attempt.id,
            f'pts_{essay_ans.id}': '8',
            f'fb_{essay_ans.id}': 'Good explanation',
        })
        self.assertEqual(resp.status_code, 302)
        grade = Grade.objects.get(assessment=target_assessment, enrollment=self.enrollment)
        self.assertEqual(grade.score, Decimal('90.00'))
        self.assertEqual(grade.graded_by, self.teacher_user)

    def test_sync_score_to_gradebook_edge_cases(self):
        self.assertIsNone(sync_score_to_gradebook(None, self.student, Decimal('10'), Decimal('10')))
        self.assertIsNone(sync_score_to_gradebook(self.q1, self.student, Decimal('10'), Decimal('0')))
        self.assertIsNone(sync_score_to_gradebook(self.q1, self.student, Decimal('10'), Decimal('-5')))

        self.enrollment.status = 'dropped'
        self.enrollment.save(update_fields=['status'])
        self.assertIsNone(sync_score_to_gradebook(self.q1, self.student, Decimal('10'), Decimal('10')))
        self.assertFalse(Grade.objects.filter(assessment=self.q1, enrollment=self.enrollment).exists())

    def test_grading_setup_validation(self):
        self.client.force_login(self.teacher_user)
        url = reverse('grading_setup', args=[self.section.id])

        self.client.post(url, {
            'action': 'update_settings',
            'passing_grade': '120',
            'late_penalty_percentage': '10',
            'grading_scale': '{"A": [90, 100]}',
        })
        self.gs.refresh_from_db()
        self.assertEqual(self.gs.passing_grade, Decimal('75.00'))

        self.client.post(url, {
            'action': 'update_settings',
            'passing_grade': '75',
            'late_penalty_percentage': '-5',
            'grading_scale': '{"A": [90, 100]}',
        })
        self.gs.refresh_from_db()
        self.assertEqual(self.gs.late_penalty_percentage, Decimal('10.00'))

        self.client.post(url, {
            'action': 'update_settings',
            'passing_grade': '70',
            'late_penalty_percentage': '10',
            'grading_scale': '{not-json',
        })
        self.gs.refresh_from_db()
        self.assertEqual(self.gs.passing_grade, Decimal('75.00'))

        self.client.post(url, {
            'action': 'add_category',
            'name': 'Extra',
            'weight': '10',
        })
        self.assertFalse(AssessmentCategory.objects.filter(grading_system=self.gs, name='Extra').exists())

    def test_student_grades_hold_blocks_html_and_csv_and_csv_escapes_formulas(self):
        Grade.objects.create(
            assessment=self.q1, enrollment=self.enrollment, score=Decimal('45.00'), feedback='=HYPERLINK("x")'
        )
        self.enrollment.final_grade = Decimal('90.00')
        self.enrollment.remarks = '+Passed'
        self.enrollment.save(update_fields=['final_grade', 'remarks'])

        self.student_user.first_name = '=Injected'
        self.student_user.save(update_fields=['first_name'])

        self.client.force_login(self.teacher_user)
        gb_csv = self.client.get(reverse('gradebook', args=[self.section.id]) + '?export=csv')
        self.assertEqual(gb_csv.status_code, 200)
        self.assertIn("'=Injected", gb_csv.content.decode())

        self.client.force_login(self.student_user)
        tr_csv = self.client.get(reverse('student_grades') + '?export=csv')
        self.assertEqual(tr_csv.status_code, 200)
        self.assertIn("'+Passed", tr_csv.content.decode())

        AccountHold.objects.create(
            student=self.student,
            hold_type='tuition',
            reason='Unpaid tuition balance',
            blocks_grades=True,
            is_active=True,
        )
        resp_html = self.client.get(reverse('student_grades'))
        self.assertEqual(resp_html.status_code, 200)
        self.assertTrue(resp_html.context['grades_blocked'])
        self.assertEqual(resp_html.context['course_reports'], [])
        self.assertIsNone(resp_html.context['gpa'])
        self.assertContains(resp_html, 'Unpaid tuition balance')
        self.assertNotContains(resp_html, 'CS201')
        self.assertNotContains(resp_html, 'Cumulative GPA')

        resp_csv = self.client.get(reverse('student_grades') + '?export=csv')
        self.assertRedirects(resp_csv, reverse('student_grades'))
