from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import ClinicProfile, MaintenanceProfile, SecurityProfile, StudentProfile, User
from campus.context_processors import unread_notifications
from campus.models import Announcement, ClinicVisit, MaintenanceTicket, Notification, SecurityLog
from campus.services import notify_user, notify_users


class CampusOperationsTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='sysadmin', password='Password123!', email='admin@school.edu', user_type='system_admin')
        self.clinic = User.objects.create_user(username='nurse', password='Password123!', user_type='clinic')
        ClinicProfile.objects.create(user=self.clinic, employee_id='CL-1', position='Nurse', hire_date=timezone.localdate())
        self.sec = User.objects.create_user(username='guard', password='Password123!', user_type='security')
        SecurityProfile.objects.create(user=self.sec, employee_id='SC-1', assigned_area='Main Gate', shift='Morning', hire_date=timezone.localdate())
        self.maint = User.objects.create_user(username='tech', password='Password123!', user_type='maintenance')
        MaintenanceProfile.objects.create(user=self.maint, employee_id='MN-1', specialization='HVAC', hire_date=timezone.localdate())

        self.student_user = User.objects.create_user(username='st_camp', password='Password123!', first_name='Jane', last_name='Doe', user_type='student')
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_id='2026-404', program='BS Nursing', year_level=1, semester=1, enrollment_date=timezone.localdate()
        )

    def test_announcements_clinic_security_maintenance(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('announcements_list'), {
            'title': 'Midterm Schedule',
            'body': 'Exams start next Monday.',
            'audience': 'all',
            'is_pinned': 'on',
        })
        self.assertTrue(Announcement.objects.filter(title='Midterm Schedule').exists())

        self.client.force_login(self.clinic)
        self.client.post(reverse('clinic_dashboard'), {
            'id_number': '2026-404',
            'chief_complaint': 'Headache',
            'treatment_given': 'Rest and hydration',
            'disposition': 'returned',
        })
        visit = ClinicVisit.objects.get(id_number='2026-404')
        self.assertEqual(visit.patient, self.student_user)

        self.client.force_login(self.sec)
        verify_resp = self.client.get(reverse('security_dashboard') + '?verify_id=2026-404')
        self.assertContains(verify_resp, 'Jane Doe')
        self.client.post(reverse('security_dashboard'), {
            'log_type': 'visitor',
            'person_name': 'Parent Visitor',
            'location': 'Main Gate',
            'details': 'Picking up transcript',
        })
        self.assertEqual(SecurityLog.objects.count(), 1)

        self.client.force_login(self.student_user)
        self.client.post(reverse('maintenance_dashboard'), {
            'action': 'create_ticket',
            'title': 'Broken AC',
            'location': 'Room 302',
            'category': 'hvac',
            'priority': 'high',
            'description': 'Not cooling',
        })
        ticket = MaintenanceTicket.objects.get(title='Broken AC')

        self.client.force_login(self.maint)
        self.client.post(reverse('maintenance_dashboard'), {
            'action': 'update_ticket',
            'ticket_id': ticket.id,
            'status': 'resolved',
            'resolution_notes': 'Replaced thermostat.',
        })
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'resolved')


class NotificationCenterTests(TestCase):
    """Tests for notification services, context processor, isolation, and mark-read views."""

    def setUp(self):
        self.user1 = User.objects.create_user(username='notif_u1', password='Password123!', user_type='student')
        self.user2 = User.objects.create_user(username='notif_u2', password='Password123!', user_type='student')
        self.factory = RequestFactory()

    def test_notify_user_and_notify_users_edge_cases(self):
        self.assertIsNone(notify_user(None, 'Ignored', 'Should no-op'))
        self.assertEqual(Notification.objects.count(), 0)

        created = notify_user(
            self.user1,
            'Grade Posted',
            'Your midterm grade is available.',
            category='academic',
            link_url='/academics/',
        )
        self.assertIsNotNone(created)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertFalse(created.is_read)

        bulk = notify_users([None, self.user1, self.user2, self.user1], 'Campus Alert', 'Gate 2 closed.')
        self.assertEqual(len(bulk), 2)
        self.assertEqual(Notification.objects.filter(recipient=self.user1).count(), 2)
        self.assertEqual(Notification.objects.filter(recipient=self.user2).count(), 1)

    def test_unread_notifications_context_processor(self):
        anon_request = self.factory.get('/')
        anon_request.user = AnonymousUser()
        with self.assertNumQueries(0):
            self.assertEqual(unread_notifications(anon_request), {'unread_notifications_count': 0})

        notify_user(self.user1, 'One', 'First unread')
        notify_user(self.user1, 'Two', 'Second unread')
        read_item = notify_user(self.user1, 'Three', 'Already read')
        read_item.is_read = True
        read_item.save(update_fields=['is_read'])
        notify_user(self.user2, 'Other', 'User 2 unread')

        auth_request = self.factory.get('/')
        auth_request.user = self.user1
        self.assertEqual(unread_notifications(auth_request), {'unread_notifications_count': 2})

    def test_notifications_list_isolation_and_mark_read(self):
        n1 = notify_user(self.user1, 'User1 First', 'Msg 1')
        n2 = notify_user(self.user1, 'User1 Second', 'Msg 2')
        n_other = notify_user(self.user2, 'User2 Secret', 'Msg Other')

        self.client.force_login(self.user1)
        resp = self.client.get(reverse('notifications_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'User1 First')
        self.assertNotContains(resp, 'User2 Secret')

        cross_resp = self.client.post(reverse('notifications_list'), {
            'action': 'mark_read',
            'notification_id': n_other.id,
        })
        self.assertEqual(cross_resp.status_code, 404)
        n_other.refresh_from_db()
        self.assertFalse(n_other.is_read)

        self.client.post(reverse('notifications_list'), {
            'action': 'mark_read',
            'notification_id': n1.id,
        })
        n1.refresh_from_db()
        n2.refresh_from_db()
        self.assertTrue(n1.is_read)
        self.assertFalse(n2.is_read)

        self.client.post(reverse('notifications_list'), {'action': 'mark_all_read'})
        n2.refresh_from_db()
        n_other.refresh_from_db()
        self.assertTrue(n2.is_read)
        self.assertFalse(n_other.is_read)
