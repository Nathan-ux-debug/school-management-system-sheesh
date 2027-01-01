from decimal import Decimal
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone
from accounts.models import StudentProfile, User


class FeeSchedule(models.Model):
    """Tuition and miscellaneous fee rates per program, year level, and semester."""

    SEMESTER_CHOICES = (
        (1, 'First Semester'),
        (2, 'Second Semester'),
        (3, 'Summer'),
    )

    program = models.CharField(max_length=100)
    year_level = models.IntegerField(validators=[MinValueValidator(1)])
    semester = models.IntegerField(choices=SEMESTER_CHOICES)
    school_year = models.CharField(max_length=9, blank=True, default='')
    tuition_per_unit = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    misc_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'fee_schedules'
        ordering = ['-school_year', 'program', 'year_level', 'semester']
        indexes = [
            models.Index(fields=['program', 'year_level', 'semester', 'is_active']),
        ]

    def __str__(self):
        sy = f"{self.school_year} " if self.school_year else ""
        return f"{sy}{self.program} Y{self.year_level} S{self.semester}"


class StudentInvoice(models.Model):
    """Term billing statement for a student."""

    STATUS_CHOICES = (
        ('unpaid', 'Unpaid'),
        ('partial', 'Partial'),
        ('paid', 'Paid'),
        ('void', 'Void'),
    )

    SEMESTER_CHOICES = (
        (1, 'First Semester'),
        (2, 'Second Semester'),
        (3, 'Summer'),
    )

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='invoices')
    school_year = models.CharField(max_length=9)
    semester = models.IntegerField(choices=SEMESTER_CHOICES)
    fee_schedule = models.ForeignKey(
        FeeSchedule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoices',
    )
    enrolled_units = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    tuition_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    misc_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='unpaid')
    due_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'student_invoices'
        unique_together = ['student', 'school_year', 'semester']
        ordering = ['-school_year', '-semester', '-created_at']
        indexes = [
            models.Index(fields=['student', 'status']),
            models.Index(fields=['school_year', 'semester']),
        ]

    def __str__(self):
        return f"{self.student.student_id} - {self.school_year} S{self.semester} ({self.status})"

    def net_total(self) -> Decimal:
        """Return net payable amount after discounts, floored at zero."""
        raw = self.tuition_amount + self.misc_amount - self.discount_amount
        return max(Decimal('0.00'), raw.quantize(Decimal('0.01')))

    def total_paid(self) -> Decimal:
        """Return sum of all recorded payments against this invoice."""
        agg = self.payments.aggregate(total=Sum('amount'))['total']
        return (agg or Decimal('0.00')).quantize(Decimal('0.01'))

    def balance(self) -> Decimal:
        """Return remaining unpaid balance, floored at 0.00."""
        remaining = self.net_total() - self.total_paid()
        return max(Decimal('0.00'), remaining.quantize(Decimal('0.01')))

    def refresh_status(self, save: bool = True) -> str:
        """Recalculate invoice status from recorded payments."""
        if self.status == 'void':
            return 'void'
        net = self.net_total()
        paid = self.total_paid()
        if paid >= net:
            new_status = 'paid'
        elif paid > Decimal('0.00'):
            new_status = 'partial'
        else:
            new_status = 'unpaid'
        if save and new_status != self.status:
            self.status = new_status
            self.save(update_fields=['status', 'updated_at'])
        return new_status


class Payment(models.Model):
    """Payment transaction applied to a student invoice."""

    METHOD_CHOICES = (
        ('cash', 'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('card', 'Card'),
        ('gcash', 'GCash / E-Wallet'),
        ('check', 'Check'),
    )

    invoice = models.ForeignKey(StudentInvoice, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    payment_method = models.CharField(max_length=30, choices=METHOD_CHOICES, default='cash')
    reference_number = models.CharField(max_length=100, blank=True)
    paid_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_payments',
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'payments'
        ordering = ['-paid_at', '-created_at']
        indexes = [
            models.Index(fields=['invoice', 'paid_at']),
        ]

    def __str__(self):
        return f"Payment {self.amount} for {self.invoice}"

    def clean(self):
        """Ensure payment amount is strictly positive."""
        if self.amount is None or Decimal(self.amount) <= Decimal('0.00'):
            raise ValidationError({'amount': 'Payment amount must be greater than zero.'})

    def save(self, *args, **kwargs):
        """Validate payment and update parent invoice status atomically."""
        self.full_clean()
        with transaction.atomic():
            super().save(*args, **kwargs)
            self.invoice.refresh_status(save=True)


class AccountHold(models.Model):
    """Administrative or financial hold gating enrollment or grade release."""

    HOLD_TYPE_CHOICES = (
        ('tuition', 'Unpaid Tuition / Balance'),
        ('library', 'Library Clearance'),
        ('document', 'Missing Documents'),
        ('disciplinary', 'Disciplinary'),
        ('other', 'Other'),
    )

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='account_holds')
    hold_type = models.CharField(max_length=30, choices=HOLD_TYPE_CHOICES, default='tuition')
    reason = models.CharField(max_length=255)
    blocks_enrollment = models.BooleanField(default=True)
    blocks_grades = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    placed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='placed_holds',
    )
    placed_at = models.DateTimeField(auto_now_add=True)
    resolved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='resolved_holds',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'account_holds'
        ordering = ['-placed_at']
        indexes = [
            models.Index(fields=['student', 'is_active']),
        ]

    def __str__(self):
        state = 'Active' if self.is_active else 'Resolved'
        return f"{self.student.student_id} - {self.hold_type} ({state})"
