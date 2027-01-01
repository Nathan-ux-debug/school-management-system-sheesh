from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from enrollment.models import Section, Enrollment
from accounts.models import User

class GradingSystem(models.Model):
    """Teacher-defined grading system for each section"""
    section = models.OneToOneField(Section, on_delete=models.CASCADE, related_name='grading_system')
    
    # Grading configuration
    passing_grade = models.DecimalField(max_digits=5, decimal_places=2, default=75.00)
    
    # Late penalty
    late_penalty_enabled = models.BooleanField(default=False)
    late_penalty_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=10.00,
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    
    # Grading scale
    grading_scale = models.TextField(
        help_text="JSON format: {'A': [90, 100], 'B': [80, 89], ...}",
        blank=True
    )
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'grading_systems'
    
    def __str__(self):
        return f"Grading System - {self.section}"


class AssessmentCategory(models.Model):
    """Types of assessments (e.g., Quiz, Exam, Project)"""
    grading_system = models.ForeignKey(GradingSystem, on_delete=models.CASCADE, related_name='categories')
    name = models.CharField(max_length=100, help_text="e.g., Quizzes, Midterm, Final, Projects")
    weight = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Percentage weight in final grade"
    )
    description = models.TextField(blank=True)
    
    class Meta:
        db_table = 'assessment_categories'
        verbose_name_plural = 'Assessment Categories'
    
    def __str__(self):
        return f"{self.name} ({self.weight}%)"


class Assessment(models.Model):
    """Individual assessments/activities"""
    category = models.ForeignKey(AssessmentCategory, on_delete=models.CASCADE, related_name='assessments')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    
    # Points
    max_points = models.DecimalField(max_digits=7, decimal_places=2, default=100.00)
    
    # Due date
    due_date = models.DateTimeField(null=True, blank=True)
    allow_late_submission = models.BooleanField(default=True)
    
    # Status
    is_published = models.BooleanField(default=False, help_text="Students can only see published assessments")
    
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'assessments'
        ordering = ['due_date']
        indexes = [
            models.Index(fields=['category', 'is_published', 'due_date']),
        ]
    
    def __str__(self):
        return f"{self.category.name} - {self.title}"


class Grade(models.Model):
    """Student grades for each assessment"""
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name='grades')
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE, related_name='grades')
    
    # Score
    score = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)]
    )
    
    # Submission
    submitted_at = models.DateTimeField(null=True, blank=True)
    is_late = models.BooleanField(default=False)
    
    # Feedback
    feedback = models.TextField(blank=True)
    rubric_scores = models.TextField(blank=True, help_text="JSON format for rubric-based grading")
    
    # Grading info
    graded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'grades'
        unique_together = ['assessment', 'enrollment']
    
    def __str__(self):
        return f"{self.enrollment.student.student_id} - {self.assessment.title} - {self.score}"
    
    def percentage(self):
        """Calculate percentage score"""
        if self.score is not None and self.assessment.max_points > 0:
            return (self.score / self.assessment.max_points) * 100
        return None