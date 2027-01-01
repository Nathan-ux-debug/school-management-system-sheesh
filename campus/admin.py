from django.contrib import admin
from unfold.admin import ModelAdmin
from .models import Announcement, ClinicVisit, MaintenanceTicket, Notification, SecurityLog


@admin.register(Announcement)
class AnnouncementAdmin(ModelAdmin):
    list_display = ['title', 'audience', 'section', 'is_pinned', 'created_at']
    list_filter = ['audience', 'is_pinned']
    search_fields = ['title', 'body']


@admin.register(ClinicVisit)
class ClinicVisitAdmin(ModelAdmin):
    list_display = ['patient_name', 'id_number', 'chief_complaint', 'disposition', 'visited_at']
    list_filter = ['disposition']
    search_fields = ['patient_name', 'id_number', 'chief_complaint']


@admin.register(SecurityLog)
class SecurityLogAdmin(ModelAdmin):
    list_display = ['log_type', 'person_name', 'location', 'logged_by', 'logged_at']
    list_filter = ['log_type', 'location']
    search_fields = ['person_name', 'id_number', 'details']


@admin.register(MaintenanceTicket)
class MaintenanceTicketAdmin(ModelAdmin):
    list_display = ['title', 'location', 'category', 'priority', 'status', 'created_at']
    list_filter = ['status', 'priority', 'category']
    search_fields = ['title', 'location', 'description']


@admin.register(Notification)
class NotificationAdmin(ModelAdmin):
    """Admin configuration for in-app notifications."""

    list_display = ['title', 'recipient', 'category', 'is_read', 'created_at']
    list_filter = ['category', 'is_read']
    search_fields = ['title', 'message', 'recipient__username', 'recipient__email']
