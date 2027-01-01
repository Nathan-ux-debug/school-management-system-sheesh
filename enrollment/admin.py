from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import AcademicTerm, Course, Enrollment, Room, Section, SectionScheduleSlot


@admin.register(AcademicTerm)
class AcademicTermAdmin(ModelAdmin):
    list_display = ['school_year', 'semester', 'name', 'is_current', 'is_enrollment_open']
    list_filter = ['semester', 'is_current', 'is_enrollment_open']
    search_fields = ['school_year', 'name']


@admin.register(Room)
class RoomAdmin(ModelAdmin):
    list_display = ['code', 'name', 'building', 'capacity', 'room_type', 'is_active']
    list_filter = ['building', 'room_type', 'is_active']
    search_fields = ['code', 'name', 'building']


@admin.register(Course)
class CourseAdmin(ModelAdmin):
    list_display = ['course_code', 'course_name', 'units', 'department', 'is_active']
    list_filter = ['department', 'is_active']
    search_fields = ['course_code', 'course_name']

@admin.register(Section)
class SectionAdmin(ModelAdmin):
    list_display = ['course', 'section_code', 'teacher', 'school_year', 'semester', 'enrolled_count']
    list_filter = ['school_year', 'semester', 'is_active']
    search_fields = ['course__course_code', 'section_code']

@admin.register(Enrollment)
class EnrollmentAdmin(ModelAdmin):
    list_display = ['student', 'section', 'status', 'enrollment_date', 'final_grade']
    list_filter = ['status', 'section__school_year']
    search_fields = ['student__student_id', 'section__course__course_code']


@admin.register(SectionScheduleSlot)
class SectionScheduleSlotAdmin(ModelAdmin):
    list_display = ['section', 'day_of_week', 'start_time', 'end_time', 'room']
    list_filter = ['day_of_week', 'section__school_year', 'section__semester']
    search_fields = ['section__course__course_code', 'section__section_code', 'room__code']