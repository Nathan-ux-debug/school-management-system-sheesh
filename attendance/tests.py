from datetime import time
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import StudentProfile, TeacherProfile, User
from attendance.models import AttendanceRecord, AttendanceSession
from enrollment.models import Course, Enrollment, Section


class AttendanceTests(TestCase):
    def setUp(self):
        self.teacher_user = User.objects.create_user(username='t_att', password='Password123!', user_type='teacher')
        self.teacher = TeacherProfile.objects.create(
            user=self.teacher_user, employee_id='T-ATT', department='Math', specialization='Calculus', hire_date=timezone.localdate()
        )
        self.student_user = User.objects.create_user(
            username='s_att', password='Password123!', first_name='Sam', last_name='Lee',
            user_type='student', biometric_id='BIO-999'
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_id='2026-500', program='BS Math', year_level=1, semester=1, enrollment_date=timezone.localdate()
        )
        course = Course.objects.create(course_code='MATH101', course_name='Calculus I', units=3, department='Math')
        self.section = Section.objects.create(
            course=course, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MWF 8:00-9:00', max_students=30,
        )
        self.enrollment = Enrollment.objects.create(student=self.student, section=self.section, status='enrolled')

    def test_session_roll_call_and_excuse_flow(self):
        self.client.force_login(self.teacher_user)
        today = timezone.localdate().isoformat()
        resp = self.client.post(reverse('attendance_teacher_home'), {
            'section_id': self.section.id,
            'date': today,
            'start_time': '08:00',
            'end_time': '09:00',
            'grace_minutes': 15,
            'notes': 'Limits',
        })
        session = AttendanceSession.objects.get(section=self.section)
        self.assertRedirects(resp, reverse('attendance_session_detail', args=[session.id]))
        rec = AttendanceRecord.objects.get(session=session, enrollment=self.enrollment)
        self.assertEqual(rec.status, 'absent')

        # Biometric check-in
        self.client.post(reverse('attendance_session_detail', args=[session.id]), {
            'action': 'checkin',
            'identifier': 'BIO-999',
        })
        rec.refresh_from_db()
        self.assertIn(rec.status, ('present', 'late'))
        self.assertEqual(rec.check_in_method, 'biometric')

        # Student submits excuse note and views attendance
        rec.status = 'absent'
        rec.save()
        self.client.force_login(self.student_user)
        self.client.post(reverse('student_attendance'), {'record_id': rec.id, 'excuse_note': 'Medical clinic visit'})
        rec.refresh_from_db()
        self.assertEqual(rec.excuse_note, 'Medical clinic visit')

        # Teacher approves excuse
        self.client.force_login(self.teacher_user)
        self.client.post(reverse('attendance_session_detail', args=[session.id]), {
            'action': 'approve_excuse',
            'record_id': rec.id,
        })
        rec.refresh_from_db()
        self.assertEqual(rec.status, 'excused')

    def test_invalid_or_negative_grace_minutes_and_time_order_rejected(self):
        self.client.force_login(self.teacher_user)
        today = timezone.localdate().isoformat()
        url = reverse('attendance_teacher_home')

        resp_alpha = self.client.post(url, {
            'section_id': self.section.id,
            'date': today,
            'start_time': '08:00',
            'end_time': '09:00',
            'grace_minutes': 'abc',
        })
        self.assertEqual(resp_alpha.status_code, 200)
        self.assertEqual(AttendanceSession.objects.count(), 0)

        resp_neg = self.client.post(url, {
            'section_id': self.section.id,
            'date': today,
            'start_time': '08:00',
            'end_time': '09:00',
            'grace_minutes': '-5',
        })
        self.assertEqual(resp_neg.status_code, 200)
        self.assertEqual(AttendanceSession.objects.count(), 0)

        resp_order = self.client.post(url, {
            'section_id': self.section.id,
            'date': today,
            'start_time': '09:00',
            'end_time': '08:00',
            'grace_minutes': '10',
        })
        self.assertEqual(resp_order.status_code, 200)
        self.assertEqual(AttendanceSession.objects.count(), 0)
