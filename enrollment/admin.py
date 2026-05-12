from django.contrib import admin
from .models import Course, Section, Enrollment

@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ['course_code', 'course_name', 'units', 'department', 'is_active']
    list_filter = ['department', 'is_active']
    search_fields = ['course_code', 'course_name']

@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ['course', 'section_code', 'teacher', 'school_year', 'semester', 'enrolled_count']
    list_filter = ['school_year', 'semester', 'is_active']
    search_fields = ['course__course_code', 'section_code']

@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ['student', 'section', 'status', 'enrollment_date', 'final_grade']
    list_filter = ['status', 'section__school_year']
    search_fields = ['student__student_id', 'section__course__course_code']