from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from accounts.models import User, StudentProfile, TeacherProfile

class Course(models.Model):
    """Course catalog"""
    course_code = models.CharField(max_length=20, unique=True)
    course_name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    units = models.IntegerField(validators=[MinValueValidator(1)])
    
    # Prerequisites
    prerequisites = models.ManyToManyField('self', symmetrical=False, blank=True)
    
    department = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'courses'
        ordering = ['course_code']
    
    def __str__(self):
        return f"{self.course_code} - {self.course_name}"


class Section(models.Model):
    """Class sections for specific courses"""
    SEMESTER_CHOICES = (
        (1, 'First Semester'),
        (2, 'Second Semester'),
        (3, 'Summer'),
    )
    
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='sections')
    section_code = models.CharField(max_length=20)
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.SET_NULL, null=True, related_name='sections')
    
    # Schedule
    school_year = models.CharField(max_length=9, help_text="e.g., 2024-2025")
    semester = models.IntegerField(choices=SEMESTER_CHOICES)
    schedule = models.TextField(help_text="e.g., MWF 10:00-11:30 AM")
    room = models.CharField(max_length=50, blank=True)
    
    # Capacity
    max_students = models.IntegerField(default=40)
    
    # Status
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'sections'
        unique_together = ['course', 'section_code', 'school_year', 'semester']
    
    def __str__(self):
        return f"{self.course.course_code} - {self.section_code}"
    
    def enrolled_count(self):
        return self.enrollments.filter(status='enrolled').count()
    
    def is_full(self):
        return self.enrolled_count() >= self.max_students


class Enrollment(models.Model):
    """Student enrollment in sections"""
    STATUS_CHOICES = (
        ('enrolled', 'Enrolled'),
        ('dropped', 'Dropped'),
        ('completed', 'Completed'),
    )
    
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='enrollments')
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='enrollments')
    
    enrollment_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='enrolled')
    
    # Final grade (populated at end of semester)
    final_grade = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    remarks = models.CharField(max_length=50, blank=True, help_text="Passed, Failed, INC, etc.")
    
    class Meta:
        db_table = 'enrollments'
        unique_together = ['student', 'section']
        ordering = ['-enrollment_date']
    
    def __str__(self):
        return f"{self.student.student_id} - {self.section}"