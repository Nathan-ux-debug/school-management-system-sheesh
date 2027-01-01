from django.db import models
from enrollment.models import Section
from accounts.models import User

class Material(models.Model):
    """Learning materials posted by teachers"""
    MATERIAL_TYPES = (
        ('document', 'Document'),
        ('video', 'Video'),
        ('link', 'External Link'),
        ('presentation', 'Presentation'),
        ('other', 'Other'),
    )
    
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='materials')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    material_type = models.CharField(max_length=20, choices=MATERIAL_TYPES, default='document')
    
    # File upload
    file = models.FileField(upload_to='learning_materials/', null=True, blank=True)
    external_link = models.URLField(blank=True, help_text="For videos or external resources")
    
    # Organization
    week_number = models.IntegerField(null=True, blank=True, help_text="Week 1, Week 2, etc.")
    topic = models.CharField(max_length=200, blank=True)
    
    # Visibility
    is_published = models.BooleanField(default=True)
    
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'materials'
        ordering = ['week_number', '-uploaded_at']
        indexes = [
            models.Index(fields=['section', 'is_published', 'week_number']),
        ]
    
    def __str__(self):
        return f"{self.section} - {self.title}"


class MaterialView(models.Model):
    """Track which students viewed materials"""
    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name='views')
    student = models.ForeignKey(User, on_delete=models.CASCADE)
    viewed_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'material_views'
        unique_together = ['material', 'student']


class Assignment(models.Model):
    """Assignments for students"""
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='assignments')
    title = models.CharField(max_length=200)
    description = models.TextField()
    instructions = models.TextField(blank=True)
    
    # Files
    attachment = models.FileField(upload_to='assignments/', null=True, blank=True)
    
    # Dates
    posted_date = models.DateTimeField(auto_now_add=True)
    due_date = models.DateTimeField()
    allow_late = models.BooleanField(default=True)
    
    # Points
    max_points = models.DecimalField(max_digits=7, decimal_places=2, default=100.00)
    assessment = models.ForeignKey(
        'grading.Assessment',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_assignments',
    )

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    
    class Meta:
        db_table = 'assignments'
        ordering = ['-due_date']
        indexes = [
            models.Index(fields=['section', 'due_date']),
        ]
    
    def __str__(self):
        return f"{self.section} - {self.title}"


class Submission(models.Model):
    """Student assignment submissions"""
    STATUS_CHOICES = (
        ('submitted', 'Submitted'),
        ('graded', 'Graded'),
        ('returned', 'Returned'),
    )
    
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='submissions')
    
    # Submission
    submission_file = models.FileField(upload_to='submissions/')
    submission_text = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    is_late = models.BooleanField(default=False)
    
    # Grading
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='graded_submissions')
    graded_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'submissions'
        unique_together = ['assignment', 'student']
    
    def __str__(self):
        return f"{self.student.username} - {self.assignment.title}"


class Discussion(models.Model):
    """Class discussion threads"""
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='discussions')
    title = models.CharField(max_length=200)
    content = models.TextField()
    
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Pinned by teacher
    is_pinned = models.BooleanField(default=False)
    
    class Meta:
        db_table = 'discussions'
        ordering = ['-is_pinned', '-created_at']
    
    def __str__(self):
        return self.title


class Comment(models.Model):
    """Comments on discussions"""
    discussion = models.ForeignKey(Discussion, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    content = models.TextField()
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'comments'
        ordering = ['created_at']
    
    def __str__(self):
        return f"Comment by {self.author.username} on {self.discussion.title}"