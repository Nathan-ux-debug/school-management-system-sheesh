from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import GradingSystem, AssessmentCategory, Assessment, Grade

@admin.register(GradingSystem)
class GradingSystemAdmin(ModelAdmin):
    list_display = ['section', 'passing_grade', 'late_penalty_enabled']

@admin.register(AssessmentCategory)
class AssessmentCategoryAdmin(ModelAdmin):
    list_display = ['grading_system', 'name', 'weight']

@admin.register(Assessment)
class AssessmentAdmin(ModelAdmin):
    list_display = ['title', 'category', 'max_points', 'due_date', 'is_published']
    list_filter = ['is_published', 'category']

@admin.register(Grade)
class GradeAdmin(ModelAdmin):
    list_display = ['enrollment', 'assessment', 'score', 'is_late', 'graded_at']
    list_filter = ['is_late', 'assessment__category']