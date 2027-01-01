from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import AccountHold, FeeSchedule, Payment, StudentInvoice


@admin.register(FeeSchedule)
class FeeScheduleAdmin(ModelAdmin):
    """Admin configuration for FeeSchedule."""

    list_display = ['program', 'year_level', 'semester', 'school_year', 'tuition_per_unit', 'misc_amount', 'is_active']
    list_filter = ['program', 'year_level', 'semester', 'is_active']
    search_fields = ['program', 'school_year']


@admin.register(StudentInvoice)
class StudentInvoiceAdmin(ModelAdmin):
    """Admin configuration for StudentInvoice."""

    list_display = ['student', 'school_year', 'semester', 'enrolled_units', 'tuition_amount', 'misc_amount', 'discount_amount', 'status']
    list_filter = ['school_year', 'semester', 'status']
    search_fields = ['student__student_id', 'student__user__first_name', 'student__user__last_name']


@admin.register(Payment)
class PaymentAdmin(ModelAdmin):
    """Admin configuration for Payment."""

    list_display = ['invoice', 'amount', 'payment_method', 'reference_number', 'paid_at', 'recorded_by']
    list_filter = ['payment_method', 'paid_at']
    search_fields = ['reference_number', 'invoice__student__student_id']


@admin.register(AccountHold)
class AccountHoldAdmin(ModelAdmin):
    """Admin configuration for AccountHold."""

    list_display = ['student', 'hold_type', 'blocks_enrollment', 'blocks_grades', 'is_active', 'placed_at']
    list_filter = ['hold_type', 'is_active', 'blocks_enrollment', 'blocks_grades']
    search_fields = ['student__student_id', 'reason']
