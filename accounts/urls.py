from django.urls import path
from . import views

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_redirect, name='dashboard_redirect'),
    path('student/', views.student_dashboard, name='student_dashboard'),
    path('teacher/', views.teacher_dashboard, name='teacher_dashboard'),
    path('guardian/', views.guardian_dashboard, name='guardian_dashboard'),
    path('guardian/student/<int:student_id>/', views.guardian_child_detail, name='guardian_child_detail'),
    path('registrar/', views.registrar_dashboard, name='registrar_dashboard'),
    path('registrar/roster/', views.registrar_roster, name='registrar_roster'),
    path('dept-head/', views.dept_head_dashboard, name='dept_head_dashboard'),
    path('admin-portal/', views.admin_portal_dashboard, name='admin_portal_dashboard'),
    path('profile/', views.profile_settings, name='profile_settings'),
    path('register/', views.register_step1_code, name='register_step1_code'),
    path('register/form/', views.register_step2_form, name='register_step2_form'),
]
