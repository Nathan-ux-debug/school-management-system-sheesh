from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from accounts.decorators import role_required
from accounts.models import StudentProfile
from campus.services import notify_user
from .models import AccountHold, FeeSchedule, Payment, StudentInvoice
from .services import (
    generate_term_invoice,
    has_enrollment_hold,
    has_grades_hold,
    record_payment,
    resolve_hold,
)


@role_required('student')
def student_ledger(request):
    """Display the logged-in student's invoices, payment history, and active holds."""
    student = getattr(request.user, 'student_profile', None)
    if student is None:
        messages.warning(request, 'Student profile not found. Please contact the registrar.')
        return redirect('profile_settings')

    invoices = (
        StudentInvoice.objects.filter(student=student)
        .prefetch_related('payments')
        .order_by('-school_year', '-semester')
    )
    active_holds = AccountHold.objects.filter(student=student, is_active=True).order_by('-placed_at')
    enroll_blocked, enroll_reason = has_enrollment_hold(student)
    grades_blocked, grades_reason = has_grades_hold(student)
    total_outstanding = sum(
        (inv.balance() for inv in invoices if inv.status != 'void'),
        Decimal('0.00'),
    )

    return render(request, 'finance/student_ledger.html', {
        'student': student,
        'invoices': invoices,
        'active_holds': active_holds,
        'enroll_blocked': enroll_blocked,
        'enroll_reason': enroll_reason,
        'grades_blocked': grades_blocked,
        'grades_reason': grades_reason,
        'total_outstanding': total_outstanding,
    })


@role_required('registrar', 'system_admin', 'admin')
def finance_manage(request):
    """Manage fee schedules, student term invoices, payments, and account holds."""
    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'create_schedule':
            _handle_create_schedule(request)
        elif action == 'generate_invoice':
            _handle_generate_invoice(request)
        elif action == 'record_payment':
            _handle_record_payment(request)
        elif action == 'place_hold':
            _handle_place_hold(request)
        elif action == 'resolve_hold':
            _handle_resolve_hold(request)
        return redirect('finance_manage')

    schedules = FeeSchedule.objects.all().order_by('-is_active', '-school_year', 'program', 'year_level', 'semester')[:50]
    invoices = (
        StudentInvoice.objects.select_related('student__user', 'fee_schedule')
        .prefetch_related('payments')
        .order_by('-created_at')[:50]
    )
    active_holds = (
        AccountHold.objects.filter(is_active=True)
        .select_related('student__user', 'placed_by')
        .order_by('-placed_at')
    )
    students = StudentProfile.objects.filter(is_active=True).select_related('user').order_by('student_id')

    return render(request, 'finance/manage.html', {
        'schedules': schedules,
        'invoices': invoices,
        'active_holds': active_holds,
        'students': students,
        'semester_choices': FeeSchedule.SEMESTER_CHOICES,
        'payment_methods': Payment.METHOD_CHOICES,
        'hold_types': AccountHold.HOLD_TYPE_CHOICES,
    })


def _handle_create_schedule(request):
    try:
        program = request.POST.get('program', '').strip()
        year_level = int(request.POST.get('year_level', '0'))
        semester = int(request.POST.get('semester', '0'))
        school_year = request.POST.get('school_year', '').strip()
        tuition_per_unit = Decimal(request.POST.get('tuition_per_unit', '0'))
        misc_amount = Decimal(request.POST.get('misc_amount', '0'))
        if not program or year_level < 1 or semester not in (1, 2, 3):
            raise ValueError('Invalid program, year level, or semester.')
        schedule = FeeSchedule(
            program=program,
            year_level=year_level,
            semester=semester,
            school_year=school_year,
            tuition_per_unit=tuition_per_unit,
            misc_amount=misc_amount,
            is_active=True,
        )
        schedule.full_clean()
        schedule.save()
        messages.success(request, f'Fee schedule {schedule} created.')
    except (ValueError, InvalidOperation, ValidationError) as exc:
        messages.error(request, f'Could not create fee schedule: {exc}')


def _handle_generate_invoice(request):
    try:
        student = get_object_or_404(StudentProfile, pk=request.POST.get('student_id'))
        school_year = request.POST.get('school_year', '').strip()
        semester = int(request.POST.get('semester', '0'))
        if not school_year or semester not in (1, 2, 3):
            raise ValueError('School year and valid semester are required.')
        invoice = generate_term_invoice(student, school_year, semester)
        notify_user(
            student.user,
            'New Term Invoice Generated',
            f'Invoice for {school_year} Sem {semester} (Net total: {invoice.net_total()}) is now available.',
            category='finance',
            link_url=reverse('finance_student_ledger'),
        )
        messages.success(
            request,
            f'Invoice generated for {student.student_id}: net total {invoice.net_total()}.',
        )
    except (ValueError, ValidationError) as exc:
        messages.error(request, f'Could not generate invoice: {exc}')


def _handle_record_payment(request):
    try:
        invoice = get_object_or_404(StudentInvoice, pk=request.POST.get('invoice_id'))
        amount = Decimal(request.POST.get('amount', '0'))
        method = request.POST.get('payment_method', 'cash').strip()
        reference = request.POST.get('reference_number', '').strip()
        notes = request.POST.get('notes', '').strip()
        record_payment(
            invoice=invoice,
            amount=amount,
            payment_method=method,
            reference_number=reference,
            recorded_by=request.user,
            notes=notes,
        )
        messages.success(request, f'Recorded payment of {amount} for {invoice.student.student_id}.')
    except (InvalidOperation, ValidationError, ValueError) as exc:
        messages.error(request, f'Payment rejected: {exc}')


def _handle_place_hold(request):
    student = get_object_or_404(StudentProfile, pk=request.POST.get('student_id'))
    hold_type = request.POST.get('hold_type', 'tuition').strip()
    reason = request.POST.get('reason', '').strip()
    if not reason:
        messages.error(request, 'A reason is required to place an account hold.')
        return
    AccountHold.objects.create(
        student=student,
        hold_type=hold_type,
        reason=reason,
        blocks_enrollment=request.POST.get('blocks_enrollment') == 'on',
        blocks_grades=request.POST.get('blocks_grades') == 'on',
        placed_by=request.user,
    )
    notify_user(
        student.user,
        'Account Hold Placed',
        f'A {hold_type} hold has been placed on your account: {reason}',
        category='finance',
        link_url=reverse('finance_student_ledger'),
    )
    messages.warning(request, f'Account hold placed on {student.student_id}.')


def _handle_resolve_hold(request):
    hold = get_object_or_404(AccountHold, pk=request.POST.get('hold_id'), is_active=True)
    resolve_hold(hold, resolved_by=request.user)
    messages.success(request, f'Hold resolved for {hold.student.student_id}.')
