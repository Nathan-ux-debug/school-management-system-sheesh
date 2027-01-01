from django.db import models
from django.utils import timezone
from enrollment.models import Section, Enrollment
from accounts.models import User

class AttendanceSession(models.Model):
    """Each class meeting/session"""
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='attendance_sessions')
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    
    # Attendance window (for late/early marking)
    attendance_open = models.DateTimeField()
    attendance_close = models.DateTimeField()
    
    notes = models.TextField(blank=True, help_text="Topic covered, announcements, etc.")
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'attendance_sessions'
        ordering = ['-date', '-start_time']
        unique_together = ['section', 'date', 'start_time']
        indexes = [
            models.Index(fields=['section', '-date']),
        ]
    
    def __str__(self):
        return f"{self.section} - {self.date} {self.start_time}"
    
    def is_open(self):
        now = timezone.now()
        return self.attendance_open <= now <= self.attendance_close


class AttendanceRecord(models.Model):
    """Individual student attendance records"""
    STATUS_CHOICES = (
        ('present', 'Present'),
        ('late', 'Late'),
        ('absent', 'Absent'),
        ('excused', 'Excused'),
    )
    
    METHOD_CHOICES = (
        ('biometric', 'Biometric Scan'),
        ('id_card', 'ID Card'),
        ('manual', 'Manual Entry'),
    )
    
    session = models.ForeignKey(AttendanceSession, on_delete=models.CASCADE, related_name='records')
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='attendance_records')
    
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='absent')
    check_in_time = models.DateTimeField(null=True, blank=True)
    check_in_method = models.CharField(max_length=20, choices=METHOD_CHOICES, default='biometric')
    
    # For excused absences
    excuse_note = models.TextField(blank=True)
    excuse_approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_excuses')
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'attendance_records'
        unique_together = ['session', 'enrollment']
        ordering = ['session', 'enrollment__student__student_id']
        indexes = [
            models.Index(fields=['enrollment', 'status']),
        ]
    
    def __str__(self):
        return f"{self.enrollment.student.student_id} - {self.session.date} - {self.status}"
    
    def mark_present(self, method='biometric'):
        """Mark student as present"""
        self.status = 'present'
        self.check_in_time = timezone.now()
        self.check_in_method = method
        self.save()
    
    def mark_late(self, method='biometric'):
        """Mark student as late"""
        self.status = 'late'
        self.check_in_time = timezone.now()
        self.check_in_method = method
        self.save()


class BiometricDevice(models.Model):
    """Track biometric devices/scanners"""
    device_id = models.CharField(max_length=50, unique=True)
    device_name = models.CharField(max_length=100)
    location = models.CharField(max_length=100)
    device_type = models.CharField(max_length=20, choices=(
        ('fingerprint', 'Fingerprint Scanner'),
        ('face', 'Face Recognition'),
        ('card', 'ID Card Reader'),
    ))
    is_active = models.BooleanField(default=True)
    last_sync = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'biometric_devices'
    
    def __str__(self):
        return f"{self.device_name} ({self.location})"