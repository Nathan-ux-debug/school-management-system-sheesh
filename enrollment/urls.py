from django.urls import path
from . import views

urlpatterns = [
    path('catalog/', views.enrollment_catalog, name='enrollment_catalog'),
    path('enroll/<int:section_id>/', views.student_enroll_action, name='student_enroll'),
    path('drop/<int:enrollment_id>/', views.student_drop_action, name='student_drop'),
    path('manage/', views.enrollment_manage, name='enrollment_manage'),
    path('section/<int:section_id>/roster/', views.section_roster, name='section_roster'),
    path('timetable/', views.student_timetable, name='student_timetable'),
]
