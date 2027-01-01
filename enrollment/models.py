from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from accounts.models import StudentProfile, TeacherProfile, User


class AcademicTerm(models.Model):
    """Normalized academic term definition."""

    SEMESTER_CHOICES = (
        (1, 'First Semester'),
        (2, 'Second Semester'),
        (3, 'Summer'),
    )

    school_year = models.CharField(max_length=9, help_text="e.g., 2026-2027")
    semester = models.IntegerField(choices=SEMESTER_CHOICES)
    name = models.CharField(max_length=100, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    is_enrollment_open = models.BooleanField(default=True)

    class Meta:
        db_table = 'academic_terms'
        unique_together = ['school_year', 'semester']
        ordering = ['-school_year', 'semester']
        indexes = [
            models.Index(fields=['is_current']),
            models.Index(fields=['school_year', 'semester']),
        ]

    def __str__(self):
        return self.name or f"{self.school_year} - {self.get_semester_display()}"


class Room(models.Model):
    """Physical or virtual classroom space."""

    ROOM_TYPE_CHOICES = (
        ('lecture', 'Lecture Room'),
        ('lab', 'Laboratory'),
        ('auditorium', 'Auditorium'),
        ('online', 'Online / Virtual'),
    )

    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=120, blank=True)
    building = models.CharField(max_length=100, blank=True)
    capacity = models.IntegerField(default=40, validators=[MinValueValidator(1)])
    room_type = models.CharField(max_length=30, choices=ROOM_TYPE_CHOICES, default='lecture')
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'rooms'
        ordering = ['code']
        indexes = [
            models.Index(fields=['building', 'is_active']),
        ]

    def __str__(self):
        return f"{self.code} ({self.building})" if self.building else self.code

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
    term = models.ForeignKey(AcademicTerm, on_delete=models.SET_NULL, null=True, blank=True, related_name='sections')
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
        indexes = [
            models.Index(fields=['school_year', 'semester', 'is_active']),
        ]
    
    def __str__(self):
        return f"{self.course.course_code} - {self.section_code}"
    
    def enrolled_count(self):
        if hasattr(self, 'active_enrolled_count'):
            return self.active_enrolled_count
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
        indexes = [
            models.Index(fields=['student', 'status']),
            models.Index(fields=['section', 'status']),
        ]
    
    def __str__(self):
        return f"{self.student.student_id} - {self.section}"


class SectionScheduleSlot(models.Model):
    """Normalized weekly time slot for a section."""

    DAY_CHOICES = (
        ('MON', 'Monday'),
        ('TUE', 'Tuesday'),
        ('WED', 'Wednesday'),
        ('THU', 'Thursday'),
        ('FRI', 'Friday'),
        ('SAT', 'Saturday'),
        ('SUN', 'Sunday'),
    )

    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='schedule_slots')
    day_of_week = models.CharField(max_length=3, choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, related_name='schedule_slots')

    class Meta:
        db_table = 'section_schedule_slots'
        ordering = ['day_of_week', 'start_time']
        indexes = [
            models.Index(fields=['section', 'day_of_week', 'start_time', 'end_time']),
            models.Index(fields=['room', 'day_of_week', 'start_time', 'end_time']),
        ]

    def __str__(self):
        room_label = f" @ {self.room.code}" if self.room_id else ""
        return f"{self.section} ({self.day_of_week} {self.start_time:%H:%M}-{self.end_time:%H:%M}{room_label})"

    def clean(self):
        """Validate time ordering and room/teacher schedule conflicts within the same term."""
        super().clean()
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError('End time must be after start time.')

        if not (self.section_id and self.day_of_week and self.start_time and self.end_time):
            return

        term_filter = (
            {'section__term': self.section.term}
            if self.section.term_id
            else {
                'section__school_year': self.section.school_year,
                'section__semester': self.section.semester,
            }
        )
        term_slots = SectionScheduleSlot.objects.filter(
            section__is_active=True,
            day_of_week=self.day_of_week,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
            **term_filter,
        ).select_related('section__course', 'section__teacher', 'room')
        if self.pk:
            term_slots = term_slots.exclude(pk=self.pk)

        if self.room_id:
            room_conflict = term_slots.filter(room_id=self.room_id).first()
            if room_conflict:
                raise ValidationError(
                    f'Room {self.room.code} is already booked by {room_conflict.section} '
                    f'({room_conflict.start_time:%H:%M}-{room_conflict.end_time:%H:%M}).'
                )

        if self.section.teacher_id:
            teacher_conflict = term_slots.filter(section__teacher_id=self.section.teacher_id).first()
            if teacher_conflict:
                raise ValidationError(
                    f'Teacher {self.section.teacher} already teaches {teacher_conflict.section} '
                    f'({teacher_conflict.start_time:%H:%M}-{teacher_conflict.end_time:%H:%M}).'
                )

    def save(self, *args, **kwargs):
        """Validate schedule slot before persisting unless skip_clean=True."""
        skip_clean = kwargs.pop('skip_clean', False)
        if not skip_clean:
            self.clean()
        return super().save(*args, **kwargs)