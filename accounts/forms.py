from django import forms
from django.contrib.auth.hashers import make_password
from .models import RegistrationCode, PendingRegistration

class CodeValidationForm(forms.Form):
    registration_code = forms.CharField(
        max_length=20,
        widget=forms.TextInput(attrs={'class': 'form-control form-control-lg code-input', 'placeholder': 'XXXXXXXX'}),
        label='Registration Code'
    )
    
    def clean_registration_code(self):
        code = self.cleaned_data['registration_code'].strip().upper()
        try:
            reg_code = RegistrationCode.objects.get(code=code)
        except RegistrationCode.DoesNotExist:
            raise forms.ValidationError('Invalid code.')
        if not reg_code.is_valid():
            raise forms.ValidationError(f'Code is {reg_code.status}.')
        return reg_code


class StudentRegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    confirm_password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control'}))
    
    class Meta:
        model = PendingRegistration
        fields = ['username', 'email', 'first_name', 'last_name', 'student_id', 'program', 
                  'year_level', 'semester', 'phone_number', 'date_of_birth', 'address',
                  'guardian_name', 'guardian_phone', 'profile_picture']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'student_id': forms.TextInput(attrs={'class': 'form-control'}),
            'program': forms.TextInput(attrs={'class': 'form-control'}),
            'year_level': forms.NumberInput(attrs={'class': 'form-control'}),
            'semester': forms.NumberInput(attrs={'class': 'form-control'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control'}),
            'date_of_birth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'guardian_name': forms.TextInput(attrs={'class': 'form-control'}),
            'guardian_phone': forms.TextInput(attrs={'class': 'form-control'}),
        }
    
    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('password') != cleaned_data.get('confirm_password'):
            raise forms.ValidationError('Passwords do not match.')
        return cleaned_data
    
    def save(self, commit=True, registration_code=None):
        pending = super().save(commit=False)
        pending.password_hash = make_password(self.cleaned_data['password'])
        pending.registration_code = registration_code
        if commit:
            pending.save()
        return pending