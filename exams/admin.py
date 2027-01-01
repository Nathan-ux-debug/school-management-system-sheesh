from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import Exam, Question, QuestionOption, ExamAttempt, Answer

@admin.register(Exam)
class ExamAdmin(ModelAdmin):
    list_display = ['title', 'section', 'exam_type', 'start_time', 'end_time', 'is_published']
    list_filter = ['exam_type', 'is_published']

@admin.register(Question)
class QuestionAdmin(ModelAdmin):
    list_display = ['exam', 'question_type', 'points', 'order']
    list_filter = ['question_type']

@admin.register(QuestionOption)
class QuestionOptionAdmin(ModelAdmin):
    list_display = ['question', 'option_text', 'is_correct']

@admin.register(ExamAttempt)
class ExamAttemptAdmin(ModelAdmin):
    list_display = ['student', 'exam', 'status', 'score', 'started_at', 'submitted_at']
    list_filter = ['status', 'exam']

@admin.register(Answer)
class AnswerAdmin(ModelAdmin):
    list_display = ['attempt', 'question', 'is_correct', 'points_earned']