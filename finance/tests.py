from datetime import date
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from accounts.models import StudentProfile, User
from enrollment.models import Course, Enrollment, Section
from enrollment.services import check_enrollment_eligibility, enroll_student
from .models import AccountHold, FeeSchedule, Payment, StudentInvoice
from .services import generate_term_invoice, has_enrollment_hold, has_grades_hold


class FinanceServicesAndModelsTests(TestCase):
    """BDD/TDD tests for tuition billing, payments, and account holds."""

    def setUp(self):
        self.student_user = User.objects.create_user(
            username='fin_student',
            password='Password123!',
            user_type='student',
            first_name='Ana',
            last_name='Reyes',
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            student_id='2026-0001',
            program='BSCS',
            year_level=1,
            semester=1,
            enrollment_date=date(2026, 8, 1),
        )
        self.registrar_user = User.objects.create_user(
            username='fin_registrar',
            password='Password123!',
            user_type='registrar',
            first_name='Ben',
            last_name='Cruz',
        )
        self.schedule = FeeSchedule.objects.create(
            program='BSCS',
            year_level=1,
            semester=1,
            school_year='2026-2027',
            tuition_per_unit=Decimal('1500.00'),
            misc_amount=Decimal('2500.00'),
            is_active=True,
        )
        course1 = Course.objects.create(
            course_code='CS101',
            course_name='Intro to CS',
            units=3,
            department='CS',
        )
        course2 = Course.objects.create(
            course_code='MATH101',
            course_name='Calculus I',
            units=4,
            department='Math',
        )
        sec1 = Section.objects.create(
            course=course1,
            section_code='A',
            school_year='2026-2027',
            semester=1,
            schedule='MWF 09:00-10:00',
        )
        sec2 = Section.objects.create(
            course=course2,
            section_code='A',
            school_year='2026-2027',
            semester=1,
            schedule='TTH 10:00-11:30',
        )
        Enrollment.objects.create(student=self.student, section=sec1, status='enrolled')
        Enrollment.objects.create(student=self.student, section=sec2, status='enrolled')

    def test_generate_term_invoice_computes_tuition_and_misc(self):
        """Invoice computes tuition = units * tuition_per_unit plus misc_amount."""
        invoice = generate_term_invoice(self.student, '2026-2027', 1)
        self.assertEqual(invoice.enrolled_units, 7)
        self.assertEqual(invoice.tuition_amount, Decimal('10500.00'))
        self.assertEqual(invoice.misc_amount, Decimal('2500.00'))
        self.assertEqual(invoice.net_total(), Decimal('13000.00'))
        self.assertEqual(invoice.balance(), Decimal('13000.00'))
        self.assertEqual(invoice.status, 'unpaid')

    def test_partial_and_full_payment_status_transitions(self):
        """Partial payments set status to partial; full coverage sets status to paid."""
        invoice = generate_term_invoice(self.student, '2026-2027', 1)
        invoice.discount_amount = Decimal('1000.00')
        invoice.save(update_fields=['discount_amount'])

        Payment.objects.create(invoice=invoice, amount=Decimal('5000.00'))
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, 'partial')
        self.assertEqual(invoice.balance(), Decimal('7000.00'))

        Payment.objects.create(invoice=invoice, amount=Decimal('7000.00'))
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, 'paid')
        self.assertEqual(invoice.balance(), Decimal('0.00'))

    def test_negative_or_zero_payment_rejected_and_overpayment_floors_balance(self):
        """Zero/negative payments raise ValidationError; overpayments floor balance at 0.00."""
        invoice = generate_term_invoice(self.student, '2026-2027', 1)

        with self.assertRaises(ValidationError):
            Payment.objects.create(invoice=invoice, amount=Decimal('0.00'))

        with self.assertRaises(ValidationError):
            Payment.objects.create(invoice=invoice, amount=Decimal('-250.00'))

        Payment.objects.create(invoice=invoice, amount=Decimal('15000.00'))
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, 'paid')
        self.assertEqual(invoice.balance(), Decimal('0.00'))

    def test_account_hold_checks(self):
        """Active holds independently gate enrollment and grade release."""
        self.assertEqual(has_enrollment_hold(self.student), (False, ''))
        self.assertEqual(has_grades_hold(self.student), (False, ''))

        AccountHold.objects.create(
            student=self.student,
            hold_type='tuition',
            reason='Unpaid balance from prior term',
            blocks_enrollment=True,
            blocks_grades=False,
        )
        self.assertEqual(has_enrollment_hold(self.student), (True, 'Unpaid balance from prior term'))
        self.assertEqual(has_grades_hold(self.student), (False, ''))

        AccountHold.objects.create(
            student=self.student,
            hold_type='library',
            reason='Unreturned textbook',
            blocks_enrollment=False,
            blocks_grades=True,
        )
        self.assertEqual(has_grades_hold(self.student), (True, 'Unreturned textbook'))

    def test_view_access_control(self):
        """Students access student ledger only; registrars access finance management only."""
        self.client.force_login(self.student_user)
        resp = self.client.get(reverse('finance_student_ledger'))
        self.assertEqual(resp.status_code, 200)

        denied = self.client.get(reverse('finance_manage'))
        self.assertEqual(denied.status_code, 302)

        self.client.force_login(self.registrar_user)
        manage_resp = self.client.get(reverse('finance_manage'))
        self.assertEqual(manage_resp.status_code, 200)

        student_denied = self.client.get(reverse('finance_student_ledger'))
        self.assertEqual(student_denied.status_code, 302)


class FinancialHoldEnforcementTests(TestCase):
    """Verify financial holds block self-enrollment and transcript CSV export."""

    def setUp(self):
        self.student_user = User.objects.create_user(
            username='hold_student',
            password='Password123!',
            user_type='student',
            first_name='Cara',
            last_name='Lim',
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            student_id='2026-HOLD-1',
            program='BSCS',
            year_level=1,
            semester=1,
            enrollment_date=date(2026, 8, 1),
        )
        self.course = Course.objects.create(
            course_code='CS102',
            course_name='Programming II',
            units=3,
            department='CS',
        )
        self.section = Section.objects.create(
            course=self.course,
            section_code='B',
            school_year='2026-2027',
            semester=1,
            schedule='MWF 13:00-14:00',
        )

    def test_enrollment_hold_blocks_self_enrollment_unless_overridden(self):
        hold = AccountHold.objects.create(
            student=self.student,
            hold_type='tuition',
            reason='Overdue tuition balance',
            blocks_enrollment=True,
            blocks_grades=False,
        )
        eligible, reason = check_enrollment_eligibility(self.student, self.section)
        self.assertFalse(eligible)
        self.assertIn('Overdue tuition balance', reason)

        enr, msg = enroll_student(self.student, self.section)
        self.assertIsNone(enr)
        self.assertIn('Overdue tuition balance', msg)

        override_enr, _ = enroll_student(self.student, self.section, override=True)
        self.assertIsNotNone(override_enr)
        self.assertEqual(override_enr.status, 'enrolled')

        hold.is_active = False
        hold.save(update_fields=['is_active'])

    def test_grades_hold_shows_banner_and_blocks_transcript_csv(self):
        hold = AccountHold.objects.create(
            student=self.student,
            hold_type='library',
            reason='Unreturned lab kit',
            blocks_enrollment=False,
            blocks_grades=True,
        )
        self.client.force_login(self.student_user)

        page_resp = self.client.get(reverse('student_grades'))
        self.assertEqual(page_resp.status_code, 200)
        self.assertContains(page_resp, 'Unreturned lab kit')

        csv_blocked_resp = self.client.get(reverse('student_grades') + '?export=csv', follow=True)
        self.assertRedirects(csv_blocked_resp, reverse('student_grades'))
        msgs = [str(m) for m in csv_blocked_resp.context['messages']]
        self.assertTrue(any('Unreturned lab kit' in m for m in msgs))

        hold.is_active = False
        hold.save(update_fields=['is_active'])

        csv_ok_resp = self.client.get(reverse('student_grades') + '?export=csv')
        self.assertEqual(csv_ok_resp.status_code, 200)
        self.assertEqual(csv_ok_resp['Content-Type'], 'text/csv')
