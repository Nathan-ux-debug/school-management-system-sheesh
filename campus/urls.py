from django.urls import path
from . import views

urlpatterns = [
    path('announcements/', views.announcements_list, name='announcements_list'),
    path('clinic/', views.clinic_dashboard, name='clinic_dashboard'),
    path('security/', views.security_dashboard, name='security_dashboard'),
    path('maintenance/', views.maintenance_dashboard, name='maintenance_dashboard'),
    path('operations/', views.campus_operations, name='campus_operations'),
    path('notifications/', views.notifications_list, name='notifications_list'),
]
