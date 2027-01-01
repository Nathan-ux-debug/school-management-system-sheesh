from decimal import Decimal
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from enrollment.models import Enrollment
from .models import AccountHold, FeeSchedule, Payment, StudentInvoice


def has_enrollment_hold(student) -> tuple[bool, str]:
    """Return whether the student has an active hold blocking enrollment and its reason."""
    hold = (
        AccountHold.objects.filter(
            student=student,
            is_active=True,
            blocks_enrollment=True,
        )
        .order_by('-placed_at')
        .first()
    )
    if hold:
        return True, hold.reason
    return False, ''


def has_grades_hold(student) -> tuple[bool, str]:
    """Return whether the student has an active hold blocking grade/transcript release."""
    hold = (
        AccountHold.objects.filter(
            student=student,
            is_active=True,
            blocks_grades=True,
        )
        .order_by('-placed_at')
        .first()
    )
    if hold:
        return True, hold.reason
    return False, ''


def _resolve_fee_schedule(student, school_year: str, semester: int) -> FeeSchedule:
    base_qs = FeeSchedule.objects.filter(
        program=student.program,
        year_level=student.year_level,
        semester=semester,
        is_active=True,
    )
    schedule = base_qs.filter(school_year=school_year).first()
    if schedule is None:
        schedule = base_qs.filter(school_year='').first()
    if schedule is None:
        schedule = base_qs.first()
    if schedule is None:
        raise ValueError(
            f"No active FeeSchedule found for {student.program} "
            f"Year {student.year_level} Semester {semester}."
        )
    return schedule


@transaction.atomic
def generate_term_invoice(student, school_year, semester) -> StudentInvoice:
    """Create or update a student's term invoice from enrolled units and active fee schedule."""
    schedule = _resolve_fee_schedule(student, school_year, semester)
    units_agg = Enrollment.objects.filter(
        student=student,
        status='enrolled',
        section__school_year=school_year,
        section__semester=semester,
    ).aggregate(total_units=Sum('section__course__units'))
    enrolled_units = units_agg['total_units'] or 0

    tuition_amount = (Decimal(enrolled_units) * schedule.tuition_per_unit).quantize(Decimal('0.01'))
    misc_amount = schedule.misc_amount.quantize(Decimal('0.01'))

    invoice, _ = StudentInvoice.objects.update_or_create(
        student=student,
        school_year=school_year,
        semester=semester,
        defaults={
            'fee_schedule': schedule,
            'enrolled_units': enrolled_units,
            'tuition_amount': tuition_amount,
            'misc_amount': misc_amount,
        },
    )
    invoice.refresh_status(save=True)
    return invoice


def record_payment(
    invoice: StudentInvoice,
    amount: Decimal,
    payment_method: str = 'cash',
    reference_number: str = '',
    recorded_by=None,
    notes: str = '',
) -> Payment:
    """Record a validated payment against an invoice."""
    return Payment.objects.create(
        invoice=invoice,
        amount=amount,
        payment_method=payment_method,
        reference_number=reference_number,
        recorded_by=recorded_by,
        notes=notes,
    )


def resolve_hold(hold: AccountHold, resolved_by=None) -> AccountHold:
    """Mark an active account hold as resolved."""
    hold.is_active = False
    hold.resolved_by = resolved_by
    hold.resolved_at = timezone.now()
    hold.save(update_fields=['is_active', 'resolved_by', 'resolved_at'])
    return hold
