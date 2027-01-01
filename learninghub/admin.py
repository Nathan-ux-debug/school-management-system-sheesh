from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import Material, Assignment, Submission, Discussion, Comment

@admin.register(Material)
class MaterialAdmin(ModelAdmin):
    list_display = ['title', 'section', 'material_type', 'is_published', 'uploaded_at']
    list_filter = ['material_type', 'is_published']

@admin.register(Assignment)
class AssignmentAdmin(ModelAdmin):
    list_display = ['title', 'section', 'due_date', 'max_points']
    list_filter = ['section', 'due_date']

@admin.register(Submission)
class SubmissionAdmin(ModelAdmin):
    list_display = ['student', 'assignment', 'submitted_at', 'is_late', 'status', 'score']
    list_filter = ['status', 'is_late']

@admin.register(Discussion)
class DiscussionAdmin(ModelAdmin):
    list_display = ['title', 'section', 'author', 'created_at', 'is_pinned']
    list_filter = ['is_pinned', 'section']

@admin.register(Comment)
class CommentAdmin(ModelAdmin):
    list_display = ['discussion', 'author', 'created_at']