from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from enrollment.models import Enrollment
from attendance.models import AttendanceRecord
from grading.models import Grade
from learninghub.models import Material, Assignment
from exams.models import Exam
from .forms import CodeValidationForm, StudentRegistrationForm
from .models import RegistrationCode

def login_view(request):
    """Login page for all users"""
    if request.user.is_authenticated:
        # Redirect based on user type
        if request.user.user_type == 'student':
            return redirect('student_dashboard')
        elif request.user.user_type == 'teacher':
            return redirect('teacher_dashboard')
        else:
            return redirect('/admin/')
    
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            
            # Redirect based on user type
            if user.user_type == 'student':
                return redirect('student_dashboard')
            elif user.user_type == 'teacher':
                return redirect('teacher_dashboard')
            else:
                return redirect('/admin/')
        else:
            messages.error(request, 'Invalid username or password')
    
    return render(request, 'accounts/login.html')


def logout_view(request):
    """Logout user"""
    logout(request)
    messages.success(request, 'You have been logged out successfully')
    return redirect('login')


@login_required
def student_dashboard(request):
    """Student dashboard - shows their courses, grades, attendance"""
    if request.user.user_type != 'student':
        return redirect('login')
    
    student_profile = request.user.student_profile
    
    # Get current enrollments
    enrollments = Enrollment.objects.filter(
        student=student_profile,
        status='enrolled'
    ).select_related('section__course', 'section__teacher__user')
    
    # Get all grades
    grades = Grade.objects.filter(
        enrollment__student=student_profile
    ).select_related('assessment__category', 'enrollment__section__course')
    
    # Calculate attendance summary
    attendance_records = AttendanceRecord.objects.filter(
        enrollment__student=student_profile
    )
    total_sessions = attendance_records.count()
    present_count = attendance_records.filter(status='present').count()
    attendance_percentage = (present_count / total_sessions * 100) if total_sessions > 0 else 0
    
    # Get upcoming assignments
    upcoming_assignments = Assignment.objects.filter(
        section__enrollments__student=student_profile
    ).order_by('due_date')[:5]
    
    # Get upcoming exams
    upcoming_exams = Exam.objects.filter(
        section__enrollments__student=student_profile,
        is_published=True
    ).order_by('start_time')[:5]
    
    context = {
        'student': student_profile,
        'enrollments': enrollments,
        'grades': grades,
        'attendance_percentage': round(attendance_percentage, 2),
        'total_sessions': total_sessions,
        'present_count': present_count,
        'upcoming_assignments': upcoming_assignments,
        'upcoming_exams': upcoming_exams,
    }
    
    return render(request, 'accounts/student_dashboard.html', context)


@login_required
def teacher_dashboard(request):
    """Teacher dashboard - shows their sections, students"""
    if request.user.user_type != 'teacher':
        return redirect('login')
    
    teacher_profile = request.user.teacher_profile
    
    # Get sections taught by this teacher
    sections = teacher_profile.sections.filter(is_active=True)
    
    # Count total students
    total_students = Enrollment.objects.filter(
        section__teacher=teacher_profile,
        status='enrolled'
    ).count()
    
    context = {
        'teacher': teacher_profile,
        'sections': sections,
        'total_students': total_students,
    }
    
    return render(request, 'accounts/teacher_dashboard.html', context)

# REPLACE the register_student function with these TWO functions:

def register_step1_code(request):
    """Step 1: Validate code"""
    if request.method == 'POST':
        form = CodeValidationForm(request.POST)
        if form.is_valid():
            reg_code = form.cleaned_data['registration_code']
            request.session['registration_code'] = reg_code.code
            return redirect('register_step2_form')
    else:
        form = CodeValidationForm()
    return render(request, 'accounts/register.html', {'form': form})


def register_step2_form(request):
    """Step 2: Complete registration"""
    code_str = request.session.get('registration_code')
    if not code_str:
        messages.error(request, 'Enter a valid code first.')
        return redirect('register_step1_code')
    
    try:
        reg_code = RegistrationCode.objects.get(code=code_str)
        if not reg_code.is_valid():
            del request.session['registration_code']
            return redirect('register_step1_code')
    except RegistrationCode.DoesNotExist:
        del request.session['registration_code']
        return redirect('register_step1_code')
    
    if request.method == 'POST':
        form = StudentRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            form.save(registration_code=reg_code)
            del request.session['registration_code']
            messages.success(request, 'Registration submitted! Wait for approval.')
            return redirect('login')
    else:
        form = StudentRegistrationForm()
    
    return render(request, 'accounts/register_form.html', {'form': form, 'code': code_str, 'user_type': 'student'})