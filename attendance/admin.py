from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import AttendanceSession, AttendanceRecord, BiometricDevice

@admin.register(AttendanceSession)
class AttendanceSessionAdmin(ModelAdmin):
    list_display = ['section', 'date', 'start_time', 'end_time', 'is_open']
    list_filter = ['date', 'section__course']
    search_fields = ['section__course__course_code']

@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(ModelAdmin):
    list_display = ['session', 'enrollment', 'status', 'check_in_time', 'check_in_method']
    list_filter = ['status', 'check_in_method', 'session__date']
    search_fields = ['enrollment__student__student_id']

@admin.register(BiometricDevice)
class BiometricDeviceAdmin(ModelAdmin):
    list_display = ['device_name', 'location', 'device_type', 'is_active']
    list_filter = ['device_type', 'is_active']