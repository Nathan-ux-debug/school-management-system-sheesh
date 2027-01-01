from django import forms
from .models import AcademicTerm, Course, Room, Section, SectionScheduleSlot


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ['course_code', 'course_name', 'description', 'units', 'department', 'prerequisites', 'is_active']
        widgets = {
            'course_code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., CS101'}),
            'course_name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'units': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'department': forms.TextInput(attrs={'class': 'form-control'}),
            'prerequisites': forms.SelectMultiple(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ['course', 'section_code', 'teacher', 'school_year', 'semester', 'schedule', 'room', 'max_students', 'is_active']
        widgets = {
            'course': forms.Select(attrs={'class': 'form-select'}),
            'section_code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., A'}),
            'teacher': forms.Select(attrs={'class': 'form-select'}),
            'school_year': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '2026-2027'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'schedule': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'MWF 09:00-10:30 AM'}),
            'room': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Room 204'}),
            'max_students': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class AcademicTermForm(forms.ModelForm):
    """Form for creating or updating academic terms."""

    class Meta:
        model = AcademicTerm
        fields = ['school_year', 'semester', 'name', 'start_date', 'end_date', 'is_current', 'is_enrollment_open']
        widgets = {
            'school_year': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '2026-2027'}),
            'semester': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Fall 2026'}),
            'start_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'is_current': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_enrollment_open': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class RoomForm(forms.ModelForm):
    """Form for creating or updating rooms."""

    class Meta:
        model = Room
        fields = ['code', 'name', 'building', 'capacity', 'room_type', 'is_active']
        widgets = {
            'code': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., RM-204'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'building': forms.TextInput(attrs={'class': 'form-control'}),
            'capacity': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'room_type': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class SectionScheduleSlotForm(forms.ModelForm):
    """Form for creating section schedule slots with conflict validation."""

    class Meta:
        model = SectionScheduleSlot
        fields = ['section', 'day_of_week', 'start_time', 'end_time', 'room']
        widgets = {
            'section': forms.Select(attrs={'class': 'form-select'}),
            'day_of_week': forms.Select(attrs={'class': 'form-select'}),
            'start_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'room': forms.Select(attrs={'class': 'form-select'}),
        }
