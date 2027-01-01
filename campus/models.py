from django.db import models
from accounts.models import User
from enrollment.models import Section


class Announcement(models.Model):
    AUDIENCE_CHOICES = (
        ('all', 'Entire School'),
        ('students', 'Students Only'),
        ('teachers', 'Faculty Only'),
        ('staff', 'Staff Only'),
    )

    title = models.CharField(max_length=200)
    body = models.TextField()
    audience = models.CharField(max_length=20, choices=AUDIENCE_CHOICES, default='all')
    section = models.ForeignKey(Section, on_delete=models.CASCADE, null=True, blank=True, related_name='announcements')
    is_pinned = models.BooleanField(default=False)
    author = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='announcements')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'campus_announcements'
        ordering = ['-is_pinned', '-created_at']
        indexes = [
            models.Index(fields=['audience', '-created_at']),
        ]

    def __str__(self):
        return self.title


class ClinicVisit(models.Model):
    DISPOSITION_CHOICES = (
        ('returned', 'Returned to Class'),
        ('rested', 'Rested in Clinic'),
        ('sent_home', 'Sent Home / Guardian Notified'),
        ('referred', 'Referred to Hospital'),
    )

    patient = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='clinic_visits')
    patient_name = models.CharField(max_length=200)
    id_number = models.CharField(max_length=30, blank=True)
    chief_complaint = models.CharField(max_length=255)
    vitals_notes = models.TextField(blank=True)
    treatment_given = models.TextField(blank=True)
    disposition = models.CharField(max_length=20, choices=DISPOSITION_CHOICES, default='returned')
    attended_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='attended_clinic_visits')
    visited_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'campus_clinic_visits'
        ordering = ['-visited_at']

    def __str__(self):
        return f'{self.patient_name} - {self.chief_complaint}'


class SecurityLog(models.Model):
    LOG_TYPES = (
        ('visitor', 'Visitor Entry'),
        ('id_check', 'ID Verification'),
        ('late_entry', 'After-Hours / Late Gate Entry'),
        ('incident', 'Security Incident'),
    )

    log_type = models.CharField(max_length=20, choices=LOG_TYPES, default='visitor')
    person_name = models.CharField(max_length=200)
    id_number = models.CharField(max_length=50, blank=True)
    location = models.CharField(max_length=100, default='Main Gate')
    details = models.TextField()
    logged_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='security_logs')
    logged_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'campus_security_logs'
        ordering = ['-logged_at']

    def __str__(self):
        return f'[{self.get_log_type_display()}] {self.person_name}'


class MaintenanceTicket(models.Model):
    CATEGORY_CHOICES = (
        ('electrical', 'Electrical'),
        ('plumbing', 'Plumbing'),
        ('hvac', 'Air Conditioning / HVAC'),
        ('it_av', 'IT / Classroom AV'),
        ('janitorial', 'Janitorial'),
        ('general', 'General Repair'),
    )
    PRIORITY_CHOICES = (
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('urgent', 'Urgent'),
    )
    STATUS_CHOICES = (
        ('open', 'Open'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
    )

    title = models.CharField(max_length=200)
    location = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='general')
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open')
    description = models.TextField()
    resolution_notes = models.TextField(blank=True)
    reported_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='reported_tickets')
    assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_tickets')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'campus_maintenance_tickets'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'priority']),
        ]

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'


class Notification(models.Model):
    """In-app notification delivered to a specific user."""

    CATEGORY_CHOICES = (
        ('general', 'General'),
        ('academic', 'Academic'),
        ('account', 'Account'),
        ('attendance', 'Attendance'),
        ('enrollment', 'Enrollment'),
        ('finance', 'Finance'),
        ('clinic', 'Clinic'),
        ('maintenance', 'Maintenance'),
        ('announcement', 'Announcement'),
    )

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='general')
    link_url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'campus_notifications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', 'is_read', '-created_at']),
        ]

    def __str__(self):
        return f'{self.recipient}: {self.title}'
