from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import StudentProfile, TeacherProfile, User
from enrollment.models import Course, Enrollment, Section
from learninghub.models import Assignment, Discussion, Material, MaterialView, Submission


class LearningHubTests(TestCase):
    def setUp(self):
        self.teacher_user = User.objects.create_user(username='t_lh', password='Password123!', user_type='teacher')
        self.teacher = TeacherProfile.objects.create(
            user=self.teacher_user, employee_id='T-LH', department='CS', specialization='Web', hire_date=timezone.localdate()
        )
        self.student_user = User.objects.create_user(username='s_lh', password='Password123!', user_type='student')
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_id='2026-800', program='BS CS', year_level=1, semester=1, enrollment_date=timezone.localdate()
        )
        course = Course.objects.create(course_code='CS105', course_name='Web Dev', units=3, department='CS')
        self.section = Section.objects.create(
            course=course, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MWF 11:00-12:00', max_students=30,
        )
        Enrollment.objects.create(student=self.student, section=self.section, status='enrolled')

    def test_materials_assignments_and_discussions(self):
        self.client.force_login(self.teacher_user)
        hub_url = reverse('section_hub', args=[self.section.id])

        self.client.post(hub_url, {
            'action': 'add_material',
            'title': 'Week 1 Slides',
            'material_type': 'presentation',
            'external_link': 'https://example.com/slides',
            'week_number': '1',
            'is_published': 'on',
        })
        mat = Material.objects.get(section=self.section, title='Week 1 Slides')

        due = (timezone.now() + timedelta(days=2)).strftime('%Y-%m-%dT%H:%M')
        self.client.post(hub_url, {
            'action': 'add_assignment',
            'title': 'HTML Lab',
            'description': 'Build a semantic page',
            'due_date': due,
            'max_points': '100',
            'allow_late': 'on',
        })
        asg = Assignment.objects.get(section=self.section, title='HTML Lab')

        # Student views material, submits assignment, posts discussion
        self.client.force_login(self.student_user)
        open_resp = self.client.get(reverse('open_material', args=[mat.id]))
        self.assertEqual(open_resp.status_code, 302)
        self.assertTrue(MaterialView.objects.filter(material=mat, student=self.student_user).exists())

        self.client.post(hub_url, {
            'action': 'submit_assignment',
            'assignment_id': asg.id,
            'submission_text': 'Completed HTML page.',
        })
        sub = Submission.objects.get(assignment=asg, student=self.student_user)
        self.assertFalse(sub.is_late)

        self.client.post(hub_url, {
            'action': 'add_discussion',
            'title': 'Lab Question',
            'content': 'Can we use Bootstrap?',
        })
        disc = Discussion.objects.get(section=self.section, title='Lab Question')

        # Teacher grades submission and replies
        self.client.force_login(self.teacher_user)
        self.client.post(hub_url, {
            'action': 'grade_submission',
            'submission_id': sub.id,
            'score': '95',
            'feedback': 'Clean semantic markup.',
        })
        sub.refresh_from_db()
        self.assertEqual(sub.status, 'graded')
        self.assertEqual(float(sub.score), 95.0)

        self.client.post(hub_url, {
            'action': 'add_comment',
            'discussion_id': disc.id,
            'content': 'Yes, Bootstrap is allowed.',
        })
        self.assertEqual(disc.comments.count(), 1)

    def test_unpublished_material_denied_to_student_and_unsafe_external_link_blocked(self):
        draft_mat = Material.objects.create(
            section=self.section,
            title='Draft Notes',
            external_link='https://example.com/draft',
            is_published=False,
            uploaded_by=self.teacher_user,
        )
        unsafe_mat = Material.objects.create(
            section=self.section,
            title='Unsafe Link',
            external_link='javascript:alert(1)',
            is_published=True,
            uploaded_by=self.teacher_user,
        )

        self.client.force_login(self.student_user)
        draft_resp = self.client.get(reverse('open_material', args=[draft_mat.id]))
        self.assertEqual(draft_resp.status_code, 404)
        self.assertFalse(MaterialView.objects.filter(material=draft_mat, student=self.student_user).exists())

        unsafe_resp = self.client.get(reverse('open_material', args=[unsafe_mat.id]), follow=True)
        self.assertRedirects(unsafe_resp, reverse('section_hub', args=[self.section.id]))
        msgs = [str(m) for m in unsafe_resp.context['messages']]
        self.assertTrue(any('http://' in m or 'https://' in m for m in msgs))

        self.client.force_login(self.teacher_user)
        teacher_draft_resp = self.client.get(reverse('open_material', args=[draft_mat.id]))
        self.assertEqual(teacher_draft_resp.status_code, 302)
        self.assertEqual(teacher_draft_resp['Location'], 'https://example.com/draft')
