# accounts/admin.py - COMPLETE ONE-STEP CREATION FOR ALL PROFILES
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group
from django.utils.html import format_html
from django import forms
from unfold.admin import ModelAdmin
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm
from .models import RegistrationCode, PendingRegistration
from .models import (
    User, StudentProfile, TeacherProfile, GuardianProfile,
    RegistrarProfile, DepartmentHeadProfile, SystemAdminProfile,
    SecurityProfile, MaintenanceProfile, ClinicProfile
)

# ============================================
# BASE FORMS FOR ONE-STEP CREATION
# ============================================

class BaseProfileForm(forms.ModelForm):
    """Base form for creating user + profile in one step"""
    username = forms.CharField(max_length=150, required=False, 
                              help_text="Leave blank to auto-generate from name")
    password = forms.CharField(widget=forms.PasswordInput, required=True, 
                              help_text="Set password for this account")
    first_name = forms.CharField(max_length=150, required=True)
    last_name = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.user:
            # Editing existing - populate user fields
            self.fields['username'].initial = self.instance.user.username
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email
            self.fields['password'].required = False
            self.fields['password'].help_text = "Leave blank to keep current password"
    
    def save(self, commit=True):
        profile = super().save(commit=False)
        user_type = self.get_user_type()
        
        if not profile.user_id:  # Creating new
            # Auto-generate username if not provided
            username = self.cleaned_data.get('username')
            if not username:
                first = self.cleaned_data['first_name'].lower().replace(' ', '')
                last = self.cleaned_data['last_name'].lower().replace(' ', '')
                username = f"{first}.{last}"
                
                # Make unique if exists
                base_username = username
                counter = 1
                while User.objects.filter(username=username).exists():
                    username = f"{base_username}{counter}"
                    counter += 1
            
            # Create user
            user = User.objects.create_user(
                username=username,
                password=self.cleaned_data['password'],
                first_name=self.cleaned_data['first_name'],
                last_name=self.cleaned_data['last_name'],
                email=self.cleaned_data['email'],
                user_type=user_type
            )
            profile.user = user
        else:  # Updating existing
            user = profile.user
            if self.cleaned_data.get('username'):  
                user.username = self.cleaned_data['username']
            user.first_name = self.cleaned_data['first_name']
            user.last_name = self.cleaned_data['last_name']
            user.email = self.cleaned_data['email']
            if self.cleaned_data.get('password'):
                user.set_password(self.cleaned_data['password'])
            user.save()
        
        if commit:
            profile.save()
        return profile
    
    def get_user_type(self):
        return 'staff'  # Override in subclasses


# ============================================
# SPECIFIC PROFILE FORMS
# ============================================

class StudentProfileForm(BaseProfileForm):
    class Meta:
        model = StudentProfile
        fields = ['student_id', 'program', 'year_level', 'semester', 'enrollment_date', 
                  'guardian_name', 'guardian_phone', 'is_active']
    
    def get_user_type(self):
        return 'student'


class TeacherProfileForm(BaseProfileForm):
    class Meta:
        model = TeacherProfile
        fields = ['employee_id', 'department', 'specialization', 'hire_date',
                  'office_location', 'office_hours', 'is_active']
    
    def get_user_type(self):
        return 'teacher'


class RegistrarProfileForm(BaseProfileForm):
    class Meta:
        model = RegistrarProfile
        fields = ['employee_id', 'position', 'hire_date',
                  'can_approve_enrollments', 'can_edit_grades', 'can_generate_reports', 'is_active']
    
    def get_user_type(self):
        return 'registrar'


class DepartmentHeadProfileForm(BaseProfileForm):
    class Meta:
        model = DepartmentHeadProfile
        fields = ['employee_id', 'department', 'hire_date', 'appointment_date',
                  'can_manage_faculty', 'can_approve_courses', 'can_view_dept_reports', 'is_active']
    
    def get_user_type(self):
        return 'dept_head'


class SystemAdminProfileForm(BaseProfileForm):
    class Meta:
        model = SystemAdminProfile
        fields = ['employee_id', 'role', 'access_level', 'hire_date', 'is_active']
    
    def get_user_type(self):
        return 'system_admin'


class SecurityProfileForm(BaseProfileForm):
    class Meta:
        model = SecurityProfile
        fields = ['employee_id', 'assigned_area', 'shift', 'hire_date',
                  'can_log_attendance', 'can_verify_ids', 'is_active']
    
    def get_user_type(self):
        return 'security'


class MaintenanceProfileForm(BaseProfileForm):
    class Meta:
        model = MaintenanceProfile
        fields = ['employee_id', 'specialization', 'assigned_building', 'hire_date', 'is_active']
    
    def get_user_type(self):
        return 'maintenance'


class ClinicProfileForm(BaseProfileForm):
    class Meta:
        model = ClinicProfile
        fields = ['employee_id', 'position', 'license_number', 'hire_date',
                  'can_access_health_records', 'can_prescribe', 'is_active']
    
    def get_user_type(self):
        return 'clinic'


class GuardianProfileForm(BaseProfileForm):
    """Admin form for creating and editing GuardianProfile with linked User."""
    class Meta:
        model = GuardianProfile
        fields = [
            'relationship', 'students',
            'can_view_grades', 'can_view_attendance', 'can_view_finance',
            'is_active',
        ]

    def get_user_type(self):
        return 'guardian'

    def save(self, commit=True):
        profile = super().save(commit=commit)
        if commit:
            self.save_m2m()
        return profile


# ============================================
# BASE ADMIN WITH COLORS
# ============================================

class ColoredProfileAdmin(ModelAdmin):
    def colored_name(self, obj):
        color = self.get_color()
        icon = self.get_icon()
        return format_html(
            '<span style="color: {}; font-weight: 600;">{} {}</span>',
            color, icon, obj.user.get_full_name() or obj.user.username
        )
    colored_name.short_description = 'Name'
    
    def get_username(self, obj):
        return obj.user.username
    get_username.short_description = 'Username'
    
    def get_email(self, obj):
        return obj.user.email
    get_email.short_description = 'Email'
    
    def status_badge(self, obj):
        if obj.is_active:
            return format_html(
                '<span style="background: {}; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: 600;">✓ Active</span>',
                '#10b981'
            )
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: 600;">✗ Inactive</span>',
            '#ef4444'
        )
    status_badge.short_description = 'Status'
    
    def get_color(self):
        return '#3b82f6'
    
    def get_icon(self):
        return '👤'


# ============================================
# STUDENT ADMIN
# ============================================

@admin.register(StudentProfile)
class StudentProfileAdmin(ColoredProfileAdmin):
    form = StudentProfileForm
    list_display = ['colored_name', 'student_id', 'get_email', 'program', 'year_level', 'status_badge']
    list_filter = ['program', 'year_level', 'semester', 'is_active']
    search_fields = ['student_id', 'user__first_name', 'user__last_name', 'user__email']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email'),
            'description': '✨ Username will auto-generate if left blank (firstname.lastname)'
        }),
        ('👨‍🎓 Student Information', {
            'fields': ('student_id', 'program', 'year_level', 'semester', 'enrollment_date', 'is_active')
        }),
        ('👨‍👩‍👧 Guardian Information', {
            'fields': ('guardian_name', 'guardian_phone'),
            'classes': ('collapse',)
        }),
    )
    
    def get_color(self):
        return '#3b82f6'  # Blue
    
    def get_icon(self):
        return '👨‍🎓'


# ============================================
# TEACHER ADMIN
# ============================================

@admin.register(TeacherProfile)
class TeacherProfileAdmin(ColoredProfileAdmin):
    form = TeacherProfileForm
    list_display = ['colored_name', 'employee_id', 'get_email', 'department', 'status_badge']
    list_filter = ['department', 'is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email'),
            'description': '✨ Username will auto-generate if left blank'
        }),
        ('👨‍🏫 Employment Information', {
            'fields': ('employee_id', 'department', 'specialization', 'hire_date', 'is_active')
        }),
        ('🏢 Office Information', {
            'fields': ('office_location', 'office_hours'),
            'classes': ('collapse',)
        }),
    )
    
    def get_color(self):
        return '#10b981'  # Green
    
    def get_icon(self):
        return '👨‍🏫'


# ============================================
# REGISTRAR ADMIN
# ============================================

@admin.register(RegistrarProfile)
class RegistrarProfileAdmin(ColoredProfileAdmin):
    form = RegistrarProfileForm
    list_display = ['colored_name', 'employee_id', 'position', 'status_badge']
    list_filter = ['is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('💼 Employment', {
            'fields': ('employee_id', 'position', 'hire_date', 'is_active')
        }),
        ('🔐 Permissions', {
            'fields': ('can_approve_enrollments', 'can_edit_grades', 'can_generate_reports'),
        }),
    )
    
    def get_color(self):
        return '#8b5cf6'  # Purple
    
    def get_icon(self):
        return '📋'


# ============================================
# DEPARTMENT HEAD ADMIN
# ============================================

@admin.register(DepartmentHeadProfile)
class DepartmentHeadProfileAdmin(ColoredProfileAdmin):
    form = DepartmentHeadProfileForm
    list_display = ['colored_name', 'employee_id', 'department', 'status_badge']
    list_filter = ['department', 'is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('💼 Employment', {
            'fields': ('employee_id', 'department', 'hire_date', 'appointment_date', 'is_active')
        }),
        ('🔐 Permissions', {
            'fields': ('can_manage_faculty', 'can_approve_courses', 'can_view_dept_reports'),
        }),
    )
    
    def get_color(self):
        return '#f59e0b'  # Orange
    
    def get_icon(self):
        return '🏛️'


# ============================================
# SYSTEM ADMIN
# ============================================

@admin.register(SystemAdminProfile)
class SystemAdminProfileAdmin(ColoredProfileAdmin):
    form = SystemAdminProfileForm
    list_display = ['colored_name', 'employee_id', 'role', 'access_level', 'status_badge']
    list_filter = ['access_level', 'is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('⚙️ Admin Information', {
            'fields': ('employee_id', 'role', 'access_level', 'hire_date', 'is_active')
        }),
    )
    
    def get_color(self):
        return '#ef4444'  # Red
    
    def get_icon(self):
        return '⚙️'


# ============================================
# SECURITY ADMIN
# ============================================

@admin.register(SecurityProfile)
class SecurityProfileAdmin(ColoredProfileAdmin):
    form = SecurityProfileForm
    list_display = ['colored_name', 'employee_id', 'assigned_area', 'shift', 'status_badge']
    list_filter = ['assigned_area', 'shift', 'is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('💼 Work Assignment', {
            'fields': ('employee_id', 'assigned_area', 'shift', 'hire_date', 'is_active')
        }),
        ('🔐 Permissions', {
            'fields': ('can_log_attendance', 'can_verify_ids'),
        }),
    )
    
    def get_color(self):
        return '#6366f1'  # Indigo
    
    def get_icon(self):
        return '🛡️'


# ============================================
# MAINTENANCE ADMIN
# ============================================

@admin.register(MaintenanceProfile)
class MaintenanceProfileAdmin(ColoredProfileAdmin):
    form = MaintenanceProfileForm
    list_display = ['colored_name', 'employee_id', 'specialization', 'assigned_building', 'status_badge']
    list_filter = ['specialization', 'is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('💼 Work Information', {
            'fields': ('employee_id', 'specialization', 'assigned_building', 'hire_date', 'is_active')
        }),
    )
    
    def get_color(self):
        return '#eab308'  # Yellow
    
    def get_icon(self):
        return '🔧'


# ============================================
# CLINIC ADMIN
# ============================================

@admin.register(ClinicProfile)
class ClinicProfileAdmin(ColoredProfileAdmin):
    form = ClinicProfileForm
    list_display = ['colored_name', 'employee_id', 'position', 'license_number', 'status_badge']
    list_filter = ['position', 'is_active']
    search_fields = ['employee_id', 'user__first_name', 'user__last_name']
    
    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('💼 Professional Information', {
            'fields': ('employee_id', 'position', 'license_number', 'hire_date', 'is_active')
        }),
        ('🔐 Permissions', {
            'fields': ('can_access_health_records', 'can_prescribe'),
        }),
    )
    
    def get_color(self):
        return '#ec4899'  # Pink
    
    def get_icon(self):
        return '⚕️'


# ============================================
# GUARDIAN ADMIN
# ============================================

@admin.register(GuardianProfile)
class GuardianProfileAdmin(ColoredProfileAdmin):
    """Admin configuration for Parent / Guardian profiles."""
    form = GuardianProfileForm
    list_display = ['colored_name', 'get_email', 'relationship', 'status_badge']
    list_filter = ['relationship', 'is_active']
    search_fields = ['user__first_name', 'user__last_name', 'user__email', 'relationship']
    filter_horizontal = ['students']

    fieldsets = (
        ('👤 User Account', {
            'fields': ('username', 'password', 'first_name', 'last_name', 'email')
        }),
        ('👨‍👩‍👧 Guardian Information', {
            'fields': ('relationship', 'students', 'is_active')
        }),
        ('🔐 Visibility Permissions', {
            'fields': ('can_view_grades', 'can_view_attendance', 'can_view_finance'),
        }),
    )

    def get_color(self):
        return '#0ea5e9'

    def get_icon(self):
        return '👨‍👩‍👧'


# ============================================
# USER ADMIN (For managing existing users)
# ============================================

@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    list_display = ['username', 'email', 'first_name', 'last_name', 'user_type', 'is_active']
    list_filter = ['user_type', 'is_active', 'is_staff']
    search_fields = ['username', 'email', 'first_name', 'last_name']

    fieldsets = (
        ('Account Info', {
            'fields': ('username', 'password', 'email')
        }),
        ('Personal Info', {
            'fields': ('first_name', 'last_name', 'phone_number', 'date_of_birth', 'address', 'profile_picture')
        }),
        ('User Type & Biometrics', {
            'fields': ('user_type', 'biometric_id')
        }),
        ('Permissions', {
            'fields': ('is_active', 'is_staff', 'is_superuser'),
            'classes': ('collapse',)
        }),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'first_name', 'last_name', 'user_type', 'password1', 'password2'),
        }),
    )


@admin.register(PendingRegistration)
class PendingRegistrationAdmin(ModelAdmin):
    list_display = ['username', 'student_id', 'first_name', 'last_name', 'program', 'status', 'submitted_at']
    list_filter = ['status', 'program', 'year_level']
    search_fields = ['username', 'student_id', 'first_name', 'last_name', 'email']
    readonly_fields = ['password_hash', 'submitted_at', 'reviewed_by', 'reviewed_at', 'approved_user']
    actions = ['approve_registrations', 'reject_registrations']

    def approve_registrations(self, request, queryset):
        approved_count = 0
        for reg in queryset.filter(status='pending'):
            reg.approve(request.user)
            approved_count += 1
        self.message_user(request, f"Approved {approved_count} student registration(s).", level=messages.SUCCESS)
    approve_registrations.short_description = "Approve selected pending registrations"

    def reject_registrations(self, request, queryset):
        rejected_count = 0
        for reg in queryset.filter(status='pending'):
            reg.reject(request.user, "Rejected via admin action.")
            rejected_count += 1
        self.message_user(request, f"Rejected {rejected_count} student registration(s).", level=messages.WARNING)
    reject_registrations.short_description = "Reject selected pending registrations"

@admin.register(RegistrationCode)
class RegistrationCodeAdmin(ModelAdmin):
    list_display = ['code', 'status', 'assigned_to_name', 'created_at', 'expires_at']
    list_filter = ['status']
    search_fields = ['code', 'assigned_to_name']
    actions = ['generate_bulk_codes']  # Add this line
    
    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
    
    # Add this action
    def generate_bulk_codes(self, request, queryset):
        from datetime import timedelta
        from django.utils import timezone
        
        # Generate 10 codes
        generated = []
        for i in range(10):
            code = RegistrationCode.generate_code(
                created_by=request.user,
                days_valid=30,
                notes="Bulk generated"
            )
            generated.append(code.code)
        
        self.message_user(request, f"Generated {len(generated)} codes: {', '.join(generated)}")
    
    generate_bulk_codes.short_description = "Generate 10 registration codes"


# ============================================
# CUSTOMIZE ADMIN SITE
# ============================================

admin.site.unregister(Group)
admin.site.site_header = "🎓 School Management System"
admin.site.site_title = "School Admin"
admin.site.index_title = "Manage School System"