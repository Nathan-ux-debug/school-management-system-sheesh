from django import forms
from django.contrib.auth.hashers import make_password
from .models import PendingRegistration, RegistrationCode, StudentProfile, User


class CodeValidationForm(forms.Form):
    registration_code = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control form-control-lg code-input', 'placeholder': 'XXXXXXXX'}),
        label='Registration Code',
    )

    def clean_registration_code(self):
        code = self.cleaned_data['registration_code'].strip().upper()
        try:
            reg_code = RegistrationCode.objects.get(code=code)
        except RegistrationCode.DoesNotExist:
            raise forms.ValidationError('Invalid registration code.')
        if not reg_code.is_valid():
            raise forms.ValidationError(f'Registration code is {reg_code.status}.')
        if hasattr(reg_code, 'pendingregistration'):
            raise forms.ValidationError('This registration code has already been submitted for approval.')
        return reg_code


class StudentRegistrationForm(forms.ModelForm):
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        help_text='At least 8 characters.',
    )
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}))

    class Meta:
        model = PendingRegistration
        fields = [
            'username', 'email', 'first_name', 'last_name', 'student_id', 'program',
            'year_level', 'semester', 'phone_number', 'date_of_birth', 'address',
            'guardian_name', 'guardian_phone', 'profile_picture',
        ]
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'student_id': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 2026-0001'}),
            'program': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., BS Computer Science'}),
            'year_level': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'max': 6}),
            'semester': forms.Select(
                choices=((1, 'First Semester'), (2, 'Second Semester'), (3, 'Summer')),
                attrs={'class': 'form-select'},
            ),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'date_of_birth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'guardian_name': forms.TextInput(attrs={'class': 'form-control'}),
            'guardian_phone': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if (
            User.objects.filter(username__iexact=username).exists()
            or PendingRegistration.objects.filter(username__iexact=username, status='pending').exists()
        ):
            raise forms.ValidationError('This username is already taken.')
        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists() or PendingRegistration.objects.filter(email__iexact=email, status='pending').exists():
            raise forms.ValidationError('An account or pending registration with this email already exists.')
        return email

    def clean_student_id(self):
        student_id = self.cleaned_data['student_id'].strip()
        if (
            StudentProfile.objects.filter(student_id__iexact=student_id).exists()
            or PendingRegistration.objects.filter(student_id__iexact=student_id, status='pending').exists()
        ):
            raise forms.ValidationError('This Student ID is already registered.')
        return student_id

    def clean_year_level(self):
        year_level = self.cleaned_data['year_level']
        if year_level < 1 or year_level > 6:
            raise forms.ValidationError('Year level must be between 1 and 6.')
        return year_level

    def clean_semester(self):
        semester = self.cleaned_data['semester']
        if semester not in (1, 2, 3):
            raise forms.ValidationError('Semester must be 1, 2, or 3.')
        return semester

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('password') != cleaned_data.get('confirm_password'):
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned_data

    def save(self, commit=True, registration_code=None):
        pending = super().save(commit=False)
        pending.password_hash = make_password(self.cleaned_data['password'])
        pending.registration_code = registration_code
        if commit:
            pending.save()
        return pending


class ProfileUpdateForm(forms.ModelForm):
    """Allow any authenticated user to update their personal contact info."""
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone_number', 'date_of_birth', 'address', 'profile_picture']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'date_of_birth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'profile_picture': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        user_qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            user_qs = user_qs.exclude(pk=self.instance.pk)
        if user_qs.exists() or PendingRegistration.objects.filter(email__iexact=email, status='pending').exists():
            raise forms.ValidationError('An account or pending registration with this email already exists.')
        return email
