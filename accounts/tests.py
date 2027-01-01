from datetime import time, timedelta
from decimal import Decimal
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from school_system.ratelimit import check_rate_limit
from school_system.settings import resolve_hosts_and_csrf_origins, resolve_secret_key
from accounts.forms import ProfileUpdateForm, StudentRegistrationForm
from accounts.models import (
    ClinicProfile,
    GuardianProfile,
    MaintenanceProfile,
    PendingRegistration,
    RegistrationCode,
    RegistrarProfile,
    SecurityProfile,
    StudentProfile,
    TeacherProfile,
    User,
)
from attendance.models import AttendanceRecord, AttendanceSession
from enrollment.models import Course, Enrollment, Section
from finance.models import AccountHold, StudentInvoice
from grading.models import Assessment, AssessmentCategory, Grade, GradingSystem


class AccountsFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.registrar_user = User.objects.create_user(
            username='reg1', password='Password123!', first_name='Reg', last_name='Staff', user_type='registrar'
        )
        RegistrarProfile.objects.create(
            user=self.registrar_user, employee_id='EMP-REG-1', hire_date=timezone.localdate()
        )
        self.code = RegistrationCode.generate_code(created_by=self.registrar_user, days_valid=7)

    def test_two_step_registration_and_registrar_approval(self):
        # Step 1: Enter valid code
        resp = self.client.post(reverse('register_step1_code'), {'registration_code': self.code.code})
        self.assertRedirects(resp, reverse('register_step2_form'))

        # Step 2: Submit registration form (renders register_form.html without TemplateDoesNotExist)
        get_resp = self.client.get(reverse('register_step2_form'))
        self.assertEqual(get_resp.status_code, 200)

        post_resp = self.client.post(reverse('register_step2_form'), {
            'username': 'newstudent',
            'email': 'newstudent@school.edu',
            'password': 'Password123!',
            'confirm_password': 'Password123!',
            'first_name': 'Alice',
            'last_name': 'Smith',
            'student_id': '2026-1001',
            'program': 'BS CS',
            'year_level': 1,
            'semester': 1,
            'phone_number': '555-0101',
            'guardian_name': 'Bob Smith',
            'guardian_phone': '555-0102',
        })
        self.assertRedirects(post_resp, reverse('login'))
        pending = PendingRegistration.objects.get(username='newstudent')
        self.assertEqual(pending.status, 'pending')

        # Registrar approves via web portal
        self.client.force_login(self.registrar_user)
        approve_resp = self.client.post(reverse('registrar_dashboard'), {
            'action': 'approve_reg',
            'reg_id': pending.id,
        })
        self.assertRedirects(approve_resp, reverse('registrar_dashboard'))

        pending.refresh_from_db()
        self.assertEqual(pending.status, 'approved')
        student_user = User.objects.get(username='newstudent')
        self.assertEqual(student_user.user_type, 'student')
        self.assertTrue(StudentProfile.objects.filter(user=student_user, student_id='2026-1001').exists())

        # Newly approved student can log in and reach student dashboard
        self.client.logout()
        login_resp = self.client.post(reverse('login'), {'username': 'newstudent', 'password': 'Password123!'})
        self.assertRedirects(login_resp, reverse('student_dashboard'))

    def test_role_redirects_and_access_control(self):
        teacher = User.objects.create_user(username='t1', password='Password123!', user_type='teacher')
        TeacherProfile.objects.create(
            user=teacher, employee_id='T-1', department='CS', specialization='AI', hire_date=timezone.localdate()
        )
        clinic = User.objects.create_user(username='c1', password='Password123!', user_type='clinic')
        ClinicProfile.objects.create(user=clinic, employee_id='C-1', position='Nurse', hire_date=timezone.localdate())
        sec = User.objects.create_user(username='s1', password='Password123!', user_type='security')
        SecurityProfile.objects.create(user=sec, employee_id='S-1', assigned_area='Gate', shift='Day', hire_date=timezone.localdate())
        maint = User.objects.create_user(username='m1', password='Password123!', user_type='maintenance')
        MaintenanceProfile.objects.create(user=maint, employee_id='M-1', specialization='Electrical', hire_date=timezone.localdate())

        for user, target in [
            (teacher, 'teacher_dashboard'),
            (clinic, 'clinic_dashboard'),
            (sec, 'security_dashboard'),
            (maint, 'maintenance_dashboard'),
            (self.registrar_user, 'registrar_dashboard'),
        ]:
            self.client.force_login(user)
            resp = self.client.get(reverse('dashboard_redirect'))
            self.assertRedirects(resp, reverse(target))

    @override_settings(RATE_LIMIT_ENABLED=True, RL_LOGIN_FAIL_LIMIT=3, RL_LOGIN_LIMIT=20, RL_REGCODE_LIMIT=2)
    def test_rate_limiting_and_login_lockout(self):
        # 1. Registration code brute-force throttling returns 429
        url_code = reverse('register_step1_code')
        r1 = self.client.post(url_code, {'registration_code': 'WRONG001'})
        self.assertEqual(r1.status_code, 200)
        r2 = self.client.post(url_code, {'registration_code': 'WRONG002'})
        self.assertEqual(r2.status_code, 200)
        r3 = self.client.post(url_code, {'registration_code': 'WRONG003'})
        self.assertEqual(r3.status_code, 429)
        self.assertIn('Retry-After', r3)

        # 2. Failed login lockout after 3 bad attempts
        login_url = reverse('login')
        for _ in range(2):
            bad = self.client.post(login_url, {'username': 'reg1', 'password': 'WrongPassword'})
            self.assertEqual(bad.status_code, 200)
        locked = self.client.post(login_url, {'username': 'reg1', 'password': 'WrongPassword'})
        self.assertEqual(locked.status_code, 429)
        # Even a subsequent attempt while locked returns 429
        still_locked = self.client.post(login_url, {'username': 'reg1', 'password': 'Password123!'})
        self.assertEqual(still_locked.status_code, 429)

    def test_double_pending_registration_approve_rejected(self):
        pending = PendingRegistration.objects.create(
            registration_code=self.code,
            username='double_student',
            email='double@school.edu',
            first_name='Double',
            last_name='Check',
            password_hash='pbkdf2_sha256$600000$test$hash',
            student_id='2026-9901',
            program='BS CS',
            year_level=1,
            semester=1,
        )
        created_user = pending.approve(self.registrar_user)
        self.assertEqual(created_user.username, 'double_student')
        with self.assertRaisesMessage(ValueError, 'Registration is not pending.'):
            pending.approve(self.registrar_user)

    def test_registration_form_rejects_pending_collisions_and_invalid_semester(self):
        PendingRegistration.objects.create(
            registration_code=self.code,
            username='pending_user',
            email='pending_user@school.edu',
            first_name='Pen',
            last_name='Ding',
            password_hash='pbkdf2_sha256$600000$test$hash',
            student_id='2026-7777',
            program='BS CS',
            year_level=1,
            semester=1,
            status='pending',
        )
        form = StudentRegistrationForm(data={
            'username': 'PENDING_USER',
            'email': 'fresh@school.edu',
            'password': 'Password123!',
            'confirm_password': 'Password123!',
            'first_name': 'New',
            'last_name': 'Student',
            'student_id': '2026-7777',
            'program': 'BS CS',
            'year_level': 1,
            'semester': 4,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('username', form.errors)
        self.assertIn('student_id', form.errors)
        self.assertIn('semester', form.errors)

    def test_profile_update_form_email_normalization_and_collision(self):
        other = User.objects.create_user(
            username='other_prof', email='taken@school.edu', password='Password123!', user_type='student'
        )
        PendingRegistration.objects.create(
            registration_code=self.code,
            username='pend_email',
            email='pend@school.edu',
            first_name='P',
            last_name='E',
            password_hash='pbkdf2_sha256$600000$test$hash',
            student_id='2026-7778',
            program='BS CS',
            year_level=1,
            semester=1,
            status='pending',
        )
        bad_user = ProfileUpdateForm(
            data={'first_name': 'Reg', 'last_name': 'Staff', 'email': ' TAKEN@school.edu '},
            instance=self.registrar_user,
        )
        self.assertFalse(bad_user.is_valid())
        self.assertIn('email', bad_user.errors)

        bad_pending = ProfileUpdateForm(
            data={'first_name': 'Reg', 'last_name': 'Staff', 'email': ' PEND@school.edu '},
            instance=self.registrar_user,
        )
        self.assertFalse(bad_pending.is_valid())
        self.assertIn('email', bad_pending.errors)

        good = ProfileUpdateForm(
            data={'first_name': 'Reg', 'last_name': 'Staff', 'email': ' Clean.Mail@School.EDU '},
            instance=self.registrar_user,
        )
        self.assertTrue(good.is_valid(), good.errors)
        self.assertEqual(good.cleaned_data['email'], 'clean.mail@school.edu')
        self.assertNotEqual(other.pk, self.registrar_user.pk)

    @override_settings(RATE_LIMIT_ENABLED=True, RL_LOGIN_FAIL_LIMIT=3, RL_LOGIN_LIMIT=20)
    def test_account_wide_lockout_across_ips_and_log_sanitization(self):
        login_url = reverse('login')
        for idx in range(2):
            resp = self.client.post(
                login_url,
                {'username': 'reg1', 'password': 'WrongPassword'},
                REMOTE_ADDR=f'10.0.0.{idx + 1}',
            )
            self.assertEqual(resp.status_code, 200)

        with self.assertLogs('school_system.security', level='WARNING') as cm:
            locked = self.client.post(
                login_url,
                {'username': 'reg1', 'password': 'WrongPassword'},
                REMOTE_ADDR='10.0.0.3',
            )
            self.assertEqual(locked.status_code, 429)

            blocked_same_acct = self.client.post(
                login_url,
                {'username': 'reg1', 'password': 'Password123!'},
                REMOTE_ADDR='10.0.0.4',
            )
            self.assertEqual(blocked_same_acct.status_code, 429)

            for attempt_ip in ('10.0.0.5', '10.0.0.6', '10.0.0.7'):
                self.client.post(
                    login_url,
                    {'username': 'bad\r\nforged', 'password': 'WrongPassword'},
                    REMOTE_ADDR=attempt_ip,
                )
        self.assertTrue(any('badforged' in rec for rec in cm.output))
        self.assertFalse(any('\r' in rec or '\n' in rec for rec in cm.output))

        cache.delete('login_lock:10.0.0.3:reg1')
        cache.delete('login_lock_acct:reg1')
        ok = self.client.post(login_url, {'username': 'reg1', 'password': 'Password123!'}, REMOTE_ADDR='10.0.0.8')
        self.assertRedirects(ok, reverse('registrar_dashboard'))

    def test_registrar_roster_csv_formula_escaping(self):
        st_user = User.objects.create_user(
            username='csv_st',
            first_name='=CMD()',
            last_name='+SUM(A1)',
            email='-bad@school.edu',
            password='Password123!',
            user_type='student',
        )
        StudentProfile.objects.create(
            user=st_user,
            student_id='@2026-01',
            program='\tBS CS',
            year_level=1,
            semester=1,
            enrollment_date=timezone.localdate(),
        )
        self.client.force_login(self.registrar_user)
        resp = self.client.get(reverse('registrar_roster'), {'export': 'csv'})
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode('utf-8')
        self.assertIn("'@2026-01", body)
        self.assertIn("'+SUM(A1)", body)
        self.assertIn("'=CMD()", body)
        self.assertIn("'-bad@school.edu", body)
        self.assertIn("'\tBS CS", body)


class GuardianPortalTests(TestCase):
    """BDD/TDD tests for the Parent / Guardian role and portal views."""

    def setUp(self):
        cache.clear()
        today = timezone.localdate()

        self.guardian_user = User.objects.create_user(
            username='guardian1',
            password='Password123!',
            first_name='Maria',
            last_name='Reyes',
            user_type='guardian',
        )
        self.guardian_profile = GuardianProfile.objects.create(
            user=self.guardian_user,
            relationship='Mother',
        )

        self.child_user = User.objects.create_user(
            username='child1',
            password='Password123!',
            first_name='Juan',
            last_name='Reyes',
            user_type='student',
        )
        self.child_student = StudentProfile.objects.create(
            user=self.child_user,
            student_id='2026-2001',
            program='BS CS',
            year_level=2,
            semester=1,
            enrollment_date=today,
        )
        self.guardian_profile.students.add(self.child_student)

        self.unlinked_user = User.objects.create_user(
            username='other1',
            password='Password123!',
            first_name='Pedro',
            last_name='Cruz',
            user_type='student',
        )
        self.unlinked_student = StudentProfile.objects.create(
            user=self.unlinked_user,
            student_id='2026-2002',
            program='BS IT',
            year_level=1,
            semester=1,
            enrollment_date=today,
        )

        self.teacher_user = User.objects.create_user(
            username='t_grd',
            password='Password123!',
            first_name='Prof',
            last_name='Santos',
            user_type='teacher',
        )
        self.teacher = TeacherProfile.objects.create(
            user=self.teacher_user,
            employee_id='EMP-T-GRD',
            department='CS',
            specialization='Systems',
            hire_date=today,
        )
        self.course = Course.objects.create(
            course_code='CS201',
            course_name='Data Structures',
            units=3,
            department='CS',
        )
        self.section = Section.objects.create(
            course=self.course,
            section_code='A',
            teacher=self.teacher,
            school_year='2026-2027',
            semester=1,
            schedule='MWF 09:00-10:00',
            room='R101',
        )
        self.enrollment = Enrollment.objects.create(
            student=self.child_student,
            section=self.section,
            status='enrolled',
        )

        now = timezone.now()
        session = AttendanceSession.objects.create(
            section=self.section,
            date=today,
            start_time=time(9, 0),
            end_time=time(10, 0),
            attendance_open=now - timedelta(minutes=30),
            attendance_close=now + timedelta(minutes=30),
            created_by=self.teacher_user,
        )
        AttendanceRecord.objects.create(
            session=session,
            enrollment=self.enrollment,
            status='present',
        )

        gs = GradingSystem.objects.create(section=self.section)
        cat = AssessmentCategory.objects.create(grading_system=gs, name='Quizzes', weight=100)
        assessment = Assessment.objects.create(
            category=cat,
            title='Quiz 1',
            max_points=100,
            is_published=True,
            created_by=self.teacher_user,
        )
        Grade.objects.create(
            assessment=assessment,
            enrollment=self.enrollment,
            score=92,
        )

    def test_guardian_login_and_dashboard_redirect(self):
        login_resp = self.client.post(reverse('login'), {
            'username': 'guardian1',
            'password': 'Password123!',
        })
        self.assertRedirects(login_resp, reverse('guardian_dashboard'))

        dash_redirect = self.client.get(reverse('dashboard_redirect'))
        self.assertRedirects(dash_redirect, reverse('guardian_dashboard'))

        dash = self.client.get(reverse('guardian_dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'Juan Reyes')
        self.assertContains(dash, '2026-2001')
        self.assertContains(dash, '100.0%')
        self.assertContains(dash, 'CS201')

    def test_guardian_child_detail_linked_vs_unlinked(self):
        self.client.force_login(self.guardian_user)

        ok_resp = self.client.get(reverse('guardian_child_detail', args=[self.child_student.id]))
        self.assertEqual(ok_resp.status_code, 200)
        self.assertContains(ok_resp, 'Data Structures')
        self.assertContains(ok_resp, 'Quiz 1')

        denied_resp = self.client.get(
            reverse('guardian_child_detail', args=[self.unlinked_student.id]),
            follow=True,
        )
        self.assertRedirects(denied_resp, reverse('guardian_dashboard'))
        msgs = [str(m) for m in denied_resp.context['messages']]
        self.assertTrue(any('permission' in m.lower() for m in msgs))

        self.client.force_login(self.child_user)
        non_guardian = self.client.get(reverse('guardian_dashboard'))
        self.assertRedirects(non_guardian, reverse('dashboard_redirect'), target_status_code=302)

    def test_guardian_visibility_flags_and_missing_profile(self):
        self.guardian_profile.can_view_grades = False
        self.guardian_profile.save()

        self.client.force_login(self.guardian_user)
        detail = self.client.get(reverse('guardian_child_detail', args=[self.child_student.id]))
        self.assertEqual(detail.status_code, 200)
        self.assertNotContains(detail, 'Published Grades')
        self.assertNotContains(detail, 'Quiz 1')
        self.assertNotContains(detail, 'Cumulative GPA')

        orphan_guardian = User.objects.create_user(
            username='orphan_grd',
            password='Password123!',
            user_type='guardian',
        )
        self.client.force_login(orphan_guardian)
        resp_dash = self.client.get(reverse('guardian_dashboard'))
        self.assertRedirects(resp_dash, reverse('profile_settings'))
        resp_detail = self.client.get(reverse('guardian_child_detail', args=[self.child_student.id]))
        self.assertRedirects(resp_detail, reverse('profile_settings'))

    def test_guardian_finance_visibility_shows_and_hides_real_balance_and_holds(self):
        StudentInvoice.objects.create(
            student=self.child_student,
            school_year='2026-2027',
            semester=1,
            enrolled_units=3,
            tuition_amount=Decimal('4500.00'),
            misc_amount=Decimal('500.00'),
            status='unpaid',
        )
        AccountHold.objects.create(
            student=self.child_student,
            hold_type='tuition',
            reason='Pending midterm tuition installment',
            is_active=True,
        )

        self.client.force_login(self.guardian_user)
        visible_resp = self.client.get(reverse('guardian_child_detail', args=[self.child_student.id]))
        self.assertEqual(visible_resp.status_code, 200)
        self.assertContains(visible_resp, '5000.00')
        self.assertContains(visible_resp, 'Pending midterm tuition installment')
        self.assertContains(visible_resp, '2026-2027 S1')

        self.guardian_profile.can_view_finance = False
        self.guardian_profile.save()
        hidden_resp = self.client.get(reverse('guardian_child_detail', args=[self.child_student.id]))
        self.assertEqual(hidden_resp.status_code, 200)
        self.assertNotContains(hidden_resp, '5000.00')
        self.assertNotContains(hidden_resp, 'Pending midterm tuition installment')
        self.assertNotContains(hidden_resp, 'Finance & Billing')


class SeedDemoSchoolCommandTests(TestCase):
    """Verify seed_demo_school management command runs idempotently."""

    def test_seed_demo_school_idempotent(self):
        call_command('seed_demo_school')
        user_count_1 = User.objects.count()
        course_count_1 = Course.objects.count()
        enrollment_count_1 = Enrollment.objects.count()

        call_command('seed_demo_school')
        self.assertEqual(User.objects.count(), user_count_1)
        self.assertEqual(Course.objects.count(), course_count_1)
        self.assertEqual(Enrollment.objects.count(), enrollment_count_1)
        self.assertTrue(User.objects.filter(username='demo_student1').exists())
        self.assertTrue(Course.objects.filter(course_code='DEMO-CS101').exists())


class DeploymentSecurityTests(TestCase):
    """BDD/TDD checks for production secret validation, Render host parsing, healthz, and static collection."""

    def setUp(self):
        cache.clear()

    def test_healthz_endpoint_returns_ok_json(self):
        resp = self.client.get(reverse('healthz'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'status': 'ok'})

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r'^healthz/?$'])
    def test_healthz_exempt_from_ssl_redirect(self):
        from django.http import JsonResponse
        from django.middleware.security import SecurityMiddleware
        from django.test import RequestFactory

        mw = SecurityMiddleware(lambda r: JsonResponse({'status': 'ok'}))
        rf = RequestFactory()
        health_resp = mw(rf.get('/healthz/'))
        self.assertEqual(health_resp.status_code, 200)
        login_resp = mw(rf.get('/accounts/login/'))
        self.assertEqual(login_resp.status_code, 301)

    @override_settings(RATE_LIMIT_ENABLED=True, RL_READ_LIMIT=2)
    def test_rate_limit_skips_healthz(self):
        for _ in range(5):
            resp = self.client.get(reverse('healthz'))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json(), {'status': 'ok'})

        self.assertTrue(check_rate_limit('healthz_test_bucket', 1, 60)[0])
        self.assertFalse(check_rate_limit('healthz_test_bucket', 1, 60)[0])
        self.assertEqual(self.client.get(reverse('healthz')).status_code, 200)

    def test_render_external_hostname_and_csrf_origins_parsing(self):
        hosts, origins = resolve_hosts_and_csrf_origins(
            'localhost,127.0.0.1',
            'http://localhost:8000',
            'school-mgmt.onrender.com',
        )
        self.assertEqual(hosts, ['localhost', '127.0.0.1', 'school-mgmt.onrender.com'])
        self.assertEqual(origins, ['http://localhost:8000', 'https://school-mgmt.onrender.com'])

        hosts_dup, origins_dup = resolve_hosts_and_csrf_origins(
            'school-mgmt.onrender.com',
            'https://school-mgmt.onrender.com',
            'school-mgmt.onrender.com',
        )
        self.assertEqual(hosts_dup, ['school-mgmt.onrender.com'])
        self.assertEqual(origins_dup, ['https://school-mgmt.onrender.com'])

    def test_secret_key_fail_closed_in_production(self):
        for bad_key in [
            '',
            'too-short',
            'django-insecure-vm&it$vx&epug96y7$=7y)f1jh*tr@5_gt0mo+j^=-8iucet4!',
            'change-me-to-a-long-random-secret-key',
        ]:
            with self.assertRaises(ImproperlyConfigured):
                resolve_secret_key(bad_key, debug=False, argv=['gunicorn'])

        valid_key = 'aB3!kL9@mN2#pQ5$rS8%tU1^vW4&xY7*zA0(cD3)eF6_gH9+jK2'
        self.assertEqual(resolve_secret_key(valid_key, debug=False, argv=['gunicorn']), valid_key)
        self.assertGreaterEqual(len(resolve_secret_key('', debug=True, argv=['runserver'])), 50)
        for cmd in ('test', 'collectstatic', 'check'):
            self.assertGreaterEqual(len(resolve_secret_key('', debug=False, argv=['manage.py', cmd])), 50)

    def test_collectstatic_dry_run_succeeds(self):
        call_command('collectstatic', '--no-input', '--dry-run', verbosity=0)

