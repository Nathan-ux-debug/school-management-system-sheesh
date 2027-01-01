from django.urls import path
from . import views

urlpatterns = [
    path('teacher/', views.grading_teacher_home, name='grading_teacher_home'),
    path('section/<int:section_id>/setup/', views.grading_setup, name='grading_setup'),
    path('section/<int:section_id>/gradebook/', views.gradebook, name='gradebook'),
    path('my/', views.student_grades, name='student_grades'),
]
