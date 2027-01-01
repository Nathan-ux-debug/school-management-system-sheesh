import uuid
from datetime import timedelta
from django.contrib.auth.models import AbstractUser
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

class User(AbstractUser):
    """Extended user model for all system users"""
    USER_TYPES = (
        # Academic Users
        ('student', 'Student'),
        ('teacher', 'Teacher'),
        
        # Administrative Users
        ('registrar', 'Registrar'),
        ('dept_head', 'Department Head'),
        ('system_admin', 'System Admin'),
        
        # Non-Academic / Support Staff
        ('security', 'Security Guard'),
        ('maintenance', 'Maintenance Staff'),
        ('clinic', 'Clinic Staff'),

        # Parent / Guardian
        ('guardian', 'Parent / Guardian'),
    )
    
    user_type = models.CharField(max_length=20, choices=USER_TYPES)
    phone_number = models.CharField(max_length=15, blank=True)
    profile_picture = models.ImageField(upload_to='profiles/', null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    address = models.TextField(blank=True)
    
    # Biometric data (hashed/encrypted in practice)
    biometric_id = models.CharField(max_length=255, unique=True, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'users'
        verbose_name = _('User')
        verbose_name_plural = _('Users')
        indexes = [
            models.Index(fields=['user_type', 'is_active']),
        ]
    
    def __str__(self):
        return f"{self.get_full_name()} ({self.get_user_type_display()})"

    def has_role(self, *roles):
        """Return True if the user matches any of the specified roles or is superuser."""
        if self.is_superuser and ('system_admin' in roles or 'admin' in roles):
            return True
        return self.user_type in roles


# ============================================
# ACADEMIC USERS
# ============================================

class StudentProfile(models.Model):
    """Student-specific information"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='student_profile')
    student_id = models.CharField(max_length=20, unique=True)
    program = models.CharField(max_length=100)
    year_level = models.IntegerField()
    semester = models.IntegerField()
    
    # Contact information
    guardian_name = models.CharField(max_length=200, blank=True)
    guardian_phone = models.CharField(max_length=15, blank=True)
    
    # Academic status
    is_active = models.BooleanField(default=True)
    enrollment_date = models.DateField()
    
    class Meta:
        db_table = 'student_profiles'
        verbose_name = 'Student Profile'
        verbose_name_plural = 'Student Profiles'
        indexes = [
            models.Index(fields=['program', 'year_level', 'is_active']),
        ]
    
    def __str__(self):
        return f"{self.student_id} - {self.user.get_full_name()}"


class GuardianProfile(models.Model):
    """Parent or guardian profile linked to one or more students."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='guardian_profile')
    relationship = models.CharField(max_length=50, default='Parent')
    students = models.ManyToManyField(StudentProfile, related_name='guardians', blank=True)

    can_view_grades = models.BooleanField(default=True)
    can_view_attendance = models.BooleanField(default=True)
    can_view_finance = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'guardian_profiles'
        verbose_name = 'Guardian Profile'
        verbose_name_plural = 'Guardian Profiles'

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.relationship})"


class TeacherProfile(models.Model):
    """Teacher-specific information"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='teacher_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    department = models.CharField(max_length=100)
    specialization = models.CharField(max_length=200)
    
    # Employment details
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True)
    
    # Optional: Office hours
    office_location = models.CharField(max_length=100, blank=True)
    office_hours = models.TextField(blank=True, help_text="e.g., Mon-Fri 2-4 PM")
    
    class Meta:
        db_table = 'teacher_profiles'
        verbose_name = 'Teacher Profile'
        verbose_name_plural = 'Teacher Profiles'
    
    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()}"


# ============================================
# ADMINISTRATIVE USERS
# ============================================

class RegistrarProfile(models.Model):
    """Registrar office staff"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='registrar_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    position = models.CharField(max_length=100, default='Registrar Staff')
    
    # Permissions
    can_approve_enrollments = models.BooleanField(default=True)
    can_edit_grades = models.BooleanField(default=True)
    can_generate_reports = models.BooleanField(default=True)
    
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'registrar_profiles'
        verbose_name = 'Registrar Profile'
        verbose_name_plural = 'Registrar Profiles'
    
    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()} (Registrar)"


class DepartmentHeadProfile(models.Model):
    """Department head information"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='dept_head_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    department = models.CharField(max_length=100)
    
    # Permissions
    can_manage_faculty = models.BooleanField(default=True)
    can_approve_courses = models.BooleanField(default=True)
    can_view_dept_reports = models.BooleanField(default=True)
    
    hire_date = models.DateField()
    appointment_date = models.DateField(help_text="Date appointed as department head")
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'dept_head_profiles'
        verbose_name = 'Department Head Profile'
        verbose_name_plural = 'Department Head Profiles'
    
    def __str__(self):
        return f"{self.department} - {self.user.get_full_name()}"


class SystemAdminProfile(models.Model):
    """System administrator"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='admin_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    role = models.CharField(max_length=100, default='System Administrator')
    
    # Full system access
    access_level = models.CharField(max_length=20, choices=(
        ('full', 'Full Access'),
        ('limited', 'Limited Access'),
    ), default='full')
    
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'system_admin_profiles'
        verbose_name = 'System Admin Profile'
        verbose_name_plural = 'System Admin Profiles'
    
    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()} (Admin)"


# ============================================
# NON-ACADEMIC / SUPPORT STAFF
# ============================================

class SecurityProfile(models.Model):
    """Security guard information"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='security_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    assigned_area = models.CharField(max_length=100, help_text="e.g., Main Gate, Building A")
    shift = models.CharField(max_length=50, help_text="e.g., Morning, Afternoon, Night")
    
    # Permissions
    can_log_attendance = models.BooleanField(default=True)
    can_verify_ids = models.BooleanField(default=True)
    
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'security_profiles'
        verbose_name = 'Security Profile'
        verbose_name_plural = 'Security Profiles'
    
    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()} ({self.assigned_area})"


class MaintenanceProfile(models.Model):
    """Maintenance staff information"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='maintenance_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    specialization = models.CharField(max_length=100, help_text="e.g., Electrician, Plumber, Janitor")
    assigned_building = models.CharField(max_length=100, blank=True)
    
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'maintenance_profiles'
        verbose_name = 'Maintenance Profile'
        verbose_name_plural = 'Maintenance Profiles'
    
    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()} ({self.specialization})"


class ClinicProfile(models.Model):
    """Clinic staff information"""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='clinic_profile')
    employee_id = models.CharField(max_length=20, unique=True)
    position = models.CharField(max_length=100, help_text="e.g., School Nurse, Doctor, Clinic Assistant")
    license_number = models.CharField(max_length=50, blank=True, help_text="Professional license number if applicable")
    
    # Permissions
    can_access_health_records = models.BooleanField(default=True)
    can_prescribe = models.BooleanField(default=False)
    
    hire_date = models.DateField()
    is_active = models.BooleanField(default=True)
    
    class Meta:
        db_table = 'clinic_profiles'
        verbose_name = 'Clinic Profile'
        verbose_name_plural = 'Clinic Profiles'
    
    def __str__(self):
        return f"{self.employee_id} - {self.user.get_full_name()} ({self.position})"

# ============================================
# REGISTRATION CODE SYSTEM
# ============================================

class RegistrationCode(models.Model):
    """Registration codes generated by admin for new students"""
    STATUS_CHOICES = (
        ('unused', 'Unused'),
        ('used', 'Used'),
        ('expired', 'Expired'),
    )
    
    code = models.CharField(max_length=20, unique=True, db_index=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_codes')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    
    # Student information
    assigned_to_name = models.CharField(max_length=200, blank=True)
    assigned_email = models.EmailField(blank=True)
    
    # Usage tracking
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='unused')
    used_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='used_code')
    used_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    
    class Meta:
        db_table = 'registration_codes'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.code} - {self.status}"
    
    def is_valid(self):
        if self.status != 'unused':
            return False
        if timezone.now() > self.expires_at:
            self.status = 'expired'
            self.save()
            return False
        return True
    
    @classmethod
    def generate_code(cls, created_by=None, days_valid=30, **kwargs):
        code = str(uuid.uuid4())[:8].upper()
        expires_at = timezone.now() + timedelta(days=days_valid)
        return cls.objects.create(code=code, created_by=created_by, expires_at=expires_at, **kwargs)


class PendingRegistration(models.Model):
    """Student registrations pending approval"""
    APPROVAL_STATUS = (
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    )
    
    registration_code = models.OneToOneField(RegistrationCode, on_delete=models.CASCADE)
    username = models.CharField(max_length=150, unique=True)
    email = models.EmailField()
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    password_hash = models.CharField(max_length=255)
    student_id = models.CharField(max_length=20, unique=True)
    program = models.CharField(max_length=100)
    year_level = models.IntegerField()
    semester = models.IntegerField()
    phone_number = models.CharField(max_length=15, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    address = models.TextField(blank=True)
    profile_picture = models.ImageField(upload_to='pending_profiles/', null=True, blank=True)
    guardian_name = models.CharField(max_length=200, blank=True)
    guardian_phone = models.CharField(max_length=15, blank=True)
    status = models.CharField(max_length=20, choices=APPROVAL_STATUS, default='pending')
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_regs')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    approved_user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reg_record')
    
    class Meta:
        db_table = 'pending_registrations'
        ordering = ['-submitted_at']
        indexes = [
            models.Index(fields=['status', '-submitted_at']),
        ]
    
    def __str__(self):
        return f"{self.username} - {self.status}"
    
    def approve(self, approved_by):
        """Create the student User and StudentProfile and mark code/request approved."""
        with transaction.atomic():
            locked = PendingRegistration.objects.select_for_update().get(pk=self.pk)
            if locked.status != 'pending':
                raise ValueError('Registration is not pending.')
            user = User.objects.create(
                username=locked.username, email=locked.email,
                first_name=locked.first_name, last_name=locked.last_name,
                password=locked.password_hash, user_type='student',
                phone_number=locked.phone_number, date_of_birth=locked.date_of_birth,
                address=locked.address, profile_picture=locked.profile_picture, is_active=True
            )
            StudentProfile.objects.create(
                user=user, student_id=locked.student_id, program=locked.program,
                year_level=locked.year_level, semester=locked.semester,
                guardian_name=locked.guardian_name, guardian_phone=locked.guardian_phone,
                enrollment_date=timezone.now().date(), is_active=True
            )
            locked.registration_code.status = 'used'
            locked.registration_code.used_by = user
            locked.registration_code.used_at = timezone.now()
            locked.registration_code.save()
            locked.status = 'approved'
            locked.reviewed_by = approved_by
            locked.reviewed_at = timezone.now()
            locked.approved_user = user
            locked.save()
            self.status = locked.status
            self.reviewed_by = locked.reviewed_by
            self.reviewed_at = locked.reviewed_at
            self.approved_user = locked.approved_user
            return user
    
    def reject(self, rejected_by, reason):
        self.status = 'rejected'
        self.reviewed_by = rejected_by
        self.reviewed_at = timezone.now()
        self.rejection_reason = reason
        self.save()