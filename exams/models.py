from django.db import models
from django.utils import timezone
from enrollment.models import Section
from accounts.models import User

class Exam(models.Model):
    """Exam/Test creation"""
    EXAM_TYPES = (
        ('quiz', 'Quiz'),
        ('midterm', 'Midterm'),
        ('final', 'Final Exam'),
        ('practice', 'Practice Test'),
    )
    
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name='exams')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    exam_type = models.CharField(max_length=20, choices=EXAM_TYPES)
    
    # Timing
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    duration_minutes = models.IntegerField(help_text="Time limit in minutes")
    
    # Settings
    total_points = models.DecimalField(max_digits=7, decimal_places=2, default=100.00)
    passing_score = models.DecimalField(max_digits=5, decimal_places=2, default=75.00)
    assessment = models.ForeignKey(
        'grading.Assessment',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='linked_exams',
    )
    
    # Security settings
    shuffle_questions = models.BooleanField(default=True)
    shuffle_options = models.BooleanField(default=True)
    show_results_immediately = models.BooleanField(default=False)
    allow_review = models.BooleanField(default=True, help_text="Allow students to review after submission")
    
    # Safe exam browser settings
    require_safe_browser = models.BooleanField(default=True)
    prevent_copy_paste = models.BooleanField(default=True)
    prevent_tab_switch = models.BooleanField(default=True)
    
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'exams'
        ordering = ['-start_time']
        indexes = [
            models.Index(fields=['section', 'is_published', 'start_time']),
        ]
    
    def __str__(self):
        return f"{self.section} - {self.title}"
    
    def is_active(self):
        now = timezone.now()
        return self.start_time <= now <= self.end_time
    
    def is_upcoming(self):
        return timezone.now() < self.start_time


class Question(models.Model):
    """Exam questions"""
    QUESTION_TYPES = (
        ('multiple_choice', 'Multiple Choice'),
        ('true_false', 'True/False'),
        ('essay', 'Essay'),
        ('fill_blank', 'Fill in the Blank'),
    )
    
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='questions')
    question_text = models.TextField()
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPES)
    points = models.DecimalField(max_digits=5, decimal_places=2, default=1.00)
    
    # For ordering
    order = models.IntegerField(default=0)
    
    # Optional: attach image/diagram
    image = models.ImageField(upload_to='exam_questions/', null=True, blank=True)
    
    class Meta:
        db_table = 'questions'
        ordering = ['exam', 'order']
    
    def __str__(self):
        return f"Q{self.order}: {self.question_text[:50]}"


class QuestionOption(models.Model):
    """Options for multiple choice questions"""
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    option_text = models.TextField()
    is_correct = models.BooleanField(default=False)
    order = models.IntegerField(default=0)
    
    class Meta:
        db_table = 'question_options'
        ordering = ['question', 'order']
    
    def __str__(self):
        return f"{self.option_text[:30]} ({'Correct' if self.is_correct else 'Incorrect'})"


class ExamAttempt(models.Model):
    """Student exam attempts"""
    STATUS_CHOICES = (
        ('in_progress', 'In Progress'),
        ('submitted', 'Submitted'),
        ('graded', 'Graded'),
    )
    
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='exam_attempts')
    
    # Timing
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    time_spent_minutes = models.IntegerField(default=0)
    
    # Scoring
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='in_progress')
    score = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    
    # Security tracking
    tab_switches = models.IntegerField(default=0)
    suspicious_activity_log = models.TextField(blank=True)
    
    class Meta:
        db_table = 'exam_attempts'
        unique_together = ['exam', 'student']
    
    def __str__(self):
        return f"{self.student.username} - {self.exam.title} - {self.status}"
    
    def auto_submit(self):
        """Auto-submit when time expires"""
        self.status = 'submitted'
        self.submitted_at = timezone.now()
        self.save()


class Answer(models.Model):
    """Student answers to questions"""
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    
    # For multiple choice/true-false
    selected_option = models.ForeignKey(QuestionOption, on_delete=models.SET_NULL, null=True, blank=True)
    
    # For essay/fill in blank
    text_answer = models.TextField(blank=True)
    
    # Grading
    is_correct = models.BooleanField(null=True, blank=True)
    points_earned = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    
    answered_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'answers'
        unique_together = ['attempt', 'question']
    
    def __str__(self):
        return f"{self.attempt.student.username} - Q{self.question.order}"