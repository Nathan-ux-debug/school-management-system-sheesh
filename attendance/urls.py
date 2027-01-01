from django.urls import path
from . import views

urlpatterns = [
    path('teacher/', views.attendance_teacher_home, name='attendance_teacher_home'),
    path('session/<int:session_id>/', views.attendance_session_detail, name='attendance_session_detail'),
    path('my/', views.student_attendance, name='student_attendance'),
]
