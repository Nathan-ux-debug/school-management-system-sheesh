import csv
import logging
from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from school_system.ratelimit import check_rate_limit, get_client_ip, too_many_requests_response
from attendance.models import AttendanceRecord
from campus.models import Announcement, MaintenanceTicket
from campus.services import notify_user
from enrollment.models import Course, Enrollment, Section
from exams.models import Exam
from finance.models import AccountHold, StudentInvoice
from grading.models import Grade
from grading.services import compute_student_gpa
from learninghub.models import Assignment
from .decorators import role_required
from .forms import CodeValidationForm, ProfileUpdateForm, StudentRegistrationForm
from .models import PendingRegistration, RegistrationCode, StudentProfile, TeacherProfile, User


def _redirect_for_user(user):
    if user.user_type == 'student':
        return redirect('student_dashboard')
    if user.user_type == 'teacher':
        return redirect('teacher_dashboard')
    if user.user_type == 'registrar':
        return redirect('registrar_dashboard')
    if user.user_type == 'dept_head':
        return redirect('dept_head_dashboard')
    if user.user_type == 'clinic':
        return redirect('clinic_dashboard')
    if user.user_type == 'security':
        return redirect('security_dashboard')
    if user.user_type == 'maintenance':
        return redirect('maintenance_dashboard')
    if user.user_type == 'guardian':
        return redirect('guardian_dashboard')
    if user.is_superuser or user.user_type in ('system_admin', 'admin'):
        return redirect('admin_portal_dashboard')
    return redirect('profile_settings')


security_logger = logging.getLogger('school_system.security')


def login_view(request):
    """Login page for all users with per-account brute-force protection."""
    if request.user.is_authenticated:
        return _redirect_for_user(request.user)

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        ip = get_client_ip(request)
        safe_username = username.replace('\r', '').replace('\n', '')
        uname = safe_username.lower()
        fail_bucket = f'login_fail:{ip}:{uname}'
        lock_key = f'login_lock:{ip}:{uname}'
        acct_fail_bucket = f'login_fail_acct:{uname}'
        acct_lock_key = f'login_lock_acct:{uname}'

        if getattr(settings, 'RATE_LIMIT_ENABLED', True) and (
            cache.get(lock_key) or (uname and cache.get(acct_lock_key))
        ):
            security_logger.warning('Locked out login attempt: username=%s ip=%s', safe_username, ip)
            return too_many_requests_response(request, 300, limit=getattr(settings, 'RL_LOGIN_FAIL_LIMIT', 5))

        user = authenticate(request, username=username, password=password)
        if user is not None:
            cache.delete(lock_key)
            if uname:
                cache.delete(acct_lock_key)
            login(request, user)
            return _redirect_for_user(user)

        if getattr(settings, 'RATE_LIMIT_ENABLED', True):
            fail_limit = getattr(settings, 'RL_LOGIN_FAIL_LIMIT', 5)
            allowed, count, _, retry_after = check_rate_limit(fail_bucket, fail_limit, 300)
            acct_allowed, acct_count, _, acct_retry = (
                check_rate_limit(acct_fail_bucket, fail_limit, 300)
                if uname
                else (True, 0, fail_limit, 300)
            )
            if not allowed or count >= fail_limit or not acct_allowed or acct_count >= fail_limit:
                cache.set(lock_key, True, timeout=300)
                if uname:
                    cache.set(acct_lock_key, True, timeout=300)
                security_logger.warning('Account login temporarily locked: username=%s ip=%s', safe_username, ip)
                return too_many_requests_response(request, max(retry_after, acct_retry), limit=fail_limit)

        messages.error(request, 'Invalid username or password.')

    return render(request, 'accounts/login.html')


def logout_view(request):
    """Logout user."""
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('login')


@login_required
def dashboard_redirect(request):
    return _redirect_for_user(request.user)


def _get_student_attendance_stats(student_profile):
    records = AttendanceRecord.objects.filter(enrollment__student=student_profile)
    total_sessions = records.count()
    attended_count = records.filter(status__in=['present', 'late', 'excused']).count()
    attendance_percentage = round((attended_count / total_sessions) * 100, 1) if total_sessions > 0 else 100.0
    return attendance_percentage, total_sessions, attended_count


@role_required('student')
def student_dashboard(request):
    """Student portal dashboard."""
    student_profile = getattr(request.user, 'student_profile', None)
    if not student_profile:
        messages.warning(request, 'Your student profile is not linked yet. Please contact the Registrar.')
        return redirect('profile_settings')

    enrollments = list(
        Enrollment.objects.filter(student=student_profile, status='enrolled')
        .select_related('section__course', 'section__teacher__user')
    )
    all_enrollments = list(
        Enrollment.objects.filter(student=student_profile).exclude(status='dropped')
        .select_related('section__course')
    )

    grades = Grade.objects.filter(
        enrollment__student=student_profile,
        assessment__is_published=True,
    ).select_related('assessment__category', 'enrollment__section__course').order_by('-graded_at', '-created_at')

    attendance_percentage, total_sessions, attended_count = _get_student_attendance_stats(student_profile)

    enrolled_section_ids = [e.section_id for e in enrollments]
    now = timezone.now()
    upcoming_assignments = Assignment.objects.filter(
        section_id__in=enrolled_section_ids,
        due_date__gte=now,
    ).select_related('section__course').order_by('due_date')[:5]

    upcoming_exams = Exam.objects.filter(
        section_id__in=enrolled_section_ids,
        is_published=True,
        end_time__gte=now,
    ).select_related('section__course').order_by('start_time')[:5]

    announcements = Announcement.objects.filter(
        Q(section__isnull=True, audience__in=['all', 'students'])
        | Q(section_id__in=enrolled_section_ids)
    ).select_related('section__course').distinct()[:5]

    return render(request, 'accounts/student_dashboard.html', {
        'student': student_profile,
        'enrollments': enrollments,
        'grades': grades,
        'gpa': compute_student_gpa(all_enrollments),
        'attendance_percentage': attendance_percentage,
        'total_sessions': total_sessions,
        'attended_count': attended_count,
        'upcoming_assignments': upcoming_assignments,
        'upcoming_exams': upcoming_exams,
        'announcements': announcements,
    })


@role_required('teacher')
def teacher_dashboard(request):
    """Teacher portal dashboard."""
    teacher_profile = getattr(request.user, 'teacher_profile', None)
    if not teacher_profile:
        messages.warning(request, 'Your teacher profile is not linked yet. Please contact administration.')
        return redirect('profile_settings')

    sections = teacher_profile.sections.filter(is_active=True).select_related('course')
    total_students = Enrollment.objects.filter(section__teacher=teacher_profile, status='enrolled').count()
    announcements = Announcement.objects.filter(
        Q(audience__in=['all', 'teachers']) | Q(section__in=sections)
    ).distinct()[:5]

    return render(request, 'accounts/teacher_dashboard.html', {
        'teacher': teacher_profile,
        'sections': sections,
        'total_students': total_students,
        'announcements': announcements,
    })


@role_required('guardian')
def guardian_dashboard(request):
    """Parent/Guardian portal dashboard listing linked students and key academic summaries."""
    guardian_profile = getattr(request.user, 'guardian_profile', None)
    if not guardian_profile or not guardian_profile.is_active:
        messages.warning(request, 'Your guardian profile is not linked yet. Please contact the Registrar.')
        return redirect('profile_settings')

    students = guardian_profile.students.filter(is_active=True).select_related('user').order_by('student_id')
    children_data = []
    for student in students:
        enrollments = list(
            Enrollment.objects.filter(student=student, status='enrolled')
            .select_related('section__course', 'section__teacher__user')
        )
        all_enrollments = list(
            Enrollment.objects.filter(student=student).exclude(status='dropped')
            .select_related('section__course')
        )
        gpa = compute_student_gpa(all_enrollments) if guardian_profile.can_view_grades else None
        if guardian_profile.can_view_attendance:
            attendance_percentage, total_sessions, attended_count = _get_student_attendance_stats(student)
        else:
            attendance_percentage, total_sessions, attended_count = None, 0, 0

        if guardian_profile.can_view_finance:
            open_invoices = list(
                StudentInvoice.objects.filter(student=student, status__in=['unpaid', 'partial'])
                .prefetch_related('payments')
            )
            outstanding_balance = sum((inv.balance() for inv in open_invoices), Decimal('0.00'))
            active_holds_count = AccountHold.objects.filter(student=student, is_active=True).count()
        else:
            outstanding_balance = None
            active_holds_count = 0

        children_data.append({
            'student': student,
            'enrollments': enrollments,
            'gpa': gpa,
            'attendance_percentage': attendance_percentage,
            'total_sessions': total_sessions,
            'attended_count': attended_count,
            'outstanding_balance': outstanding_balance,
            'active_holds_count': active_holds_count,
        })

    return render(request, 'accounts/guardian_dashboard.html', {
        'guardian': guardian_profile,
        'children_data': children_data,
    })


@role_required('guardian')
def guardian_child_detail(request, student_id):
    """Detailed academic view for a single student explicitly linked to the guardian."""
    guardian_profile = getattr(request.user, 'guardian_profile', None)
    if not guardian_profile or not guardian_profile.is_active:
        messages.warning(request, 'Your guardian profile is not linked yet. Please contact the Registrar.')
        return redirect('profile_settings')

    student = guardian_profile.students.filter(pk=student_id, is_active=True).select_related('user').first()
    if not student:
        messages.warning(request, 'You do not have permission to view that student.')
        return redirect('guardian_dashboard')

    enrollments = list(
        Enrollment.objects.filter(student=student, status='enrolled')
        .select_related('section__course', 'section__teacher__user')
    )
    all_enrollments = list(
        Enrollment.objects.filter(student=student).exclude(status='dropped')
        .select_related('section__course')
    )

    if guardian_profile.can_view_grades:
        grades = Grade.objects.filter(
            enrollment__student=student,
            assessment__is_published=True,
        ).select_related('assessment__category', 'enrollment__section__course').order_by('-graded_at', '-created_at')
        gpa = compute_student_gpa(all_enrollments)
    else:
        grades = Grade.objects.none()
        gpa = None

    if guardian_profile.can_view_attendance:
        attendance_percentage, total_sessions, attended_count = _get_student_attendance_stats(student)
        recent_attendance = AttendanceRecord.objects.filter(
            enrollment__student=student
        ).select_related('session__section__course').order_by('-session__date', '-session__start_time')[:10]
    else:
        attendance_percentage, total_sessions, attended_count = None, 0, 0
        recent_attendance = AttendanceRecord.objects.none()

    if guardian_profile.can_view_finance:
        open_invoices = list(
            StudentInvoice.objects.filter(student=student, status__in=['unpaid', 'partial'])
            .prefetch_related('payments')
            .order_by('-school_year', '-semester')
        )
        outstanding_balance = sum((inv.balance() for inv in open_invoices), Decimal('0.00'))
        active_holds = list(
            AccountHold.objects.filter(student=student, is_active=True).order_by('-placed_at')
        )
    else:
        open_invoices = []
        outstanding_balance = None
        active_holds = []

    return render(request, 'accounts/guardian_child_detail.html', {
        'guardian': guardian_profile,
        'student': student,
        'enrollments': enrollments,
        'grades': grades,
        'gpa': gpa,
        'attendance_percentage': attendance_percentage,
        'total_sessions': total_sessions,
        'attended_count': attended_count,
        'recent_attendance': recent_attendance,
        'open_invoices': open_invoices,
        'outstanding_balance': outstanding_balance,
        'active_holds': active_holds,
    })


@role_required('registrar', 'system_admin', 'admin')
def registrar_dashboard(request):
    """Registrar portal: approve/reject pending registrations and issue registration codes."""
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'approve_reg':
            reg = get_object_or_404(PendingRegistration, pk=request.POST.get('reg_id'), status='pending')
            user = reg.approve(request.user)
            notify_user(
                user,
                'Welcome to School Portal',
                f'Your registration ({reg.student_id}) has been approved.',
                category='account',
                link_url=reverse('student_dashboard'),
            )
            messages.success(request, f'Approved registration for {user.get_full_name()} ({reg.student_id}).')
            return redirect('registrar_dashboard')
        elif action == 'reject_reg':
            reg = get_object_or_404(PendingRegistration, pk=request.POST.get('reg_id'), status='pending')
            reason = request.POST.get('rejection_reason', '').strip() or 'Rejected by Registrar.'
            reg.reject(request.user, reason)
            messages.warning(request, f'Rejected registration for {reg.username}.')
            return redirect('registrar_dashboard')
        elif action == 'generate_codes':
            count = min(25, max(1, int(request.POST.get('count') or 1)))
            days_valid = min(365, max(1, int(request.POST.get('days_valid') or 30)))
            assigned_to = request.POST.get('assigned_to_name', '').strip()
            assigned_email = request.POST.get('assigned_email', '').strip()
            notes = request.POST.get('notes', '').strip()
            generated = []
            for _ in range(count):
                code_obj = RegistrationCode.generate_code(
                    created_by=request.user,
                    days_valid=days_valid,
                    assigned_to_name=assigned_to if count == 1 else '',
                    assigned_email=assigned_email if count == 1 else '',
                    notes=notes,
                )
                generated.append(code_obj.code)
            messages.success(request, f'Generated {len(generated)} registration code(s): {", ".join(generated)}')
            return redirect('registrar_dashboard')

    pending_regs = PendingRegistration.objects.filter(status='pending').select_related('registration_code')
    recent_reviewed = PendingRegistration.objects.exclude(status='pending').select_related('reviewed_by')[:15]
    codes = RegistrationCode.objects.all()[:20]
    return render(request, 'accounts/registrar_dashboard.html', {
        'pending_regs': pending_regs,
        'recent_reviewed': recent_reviewed,
        'codes': codes,
    })


def _csv_safe(value):
    text = '' if value is None else str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


@role_required('registrar', 'dept_head', 'system_admin', 'admin')
def registrar_roster(request):
    """Searchable master student roster with CSV export."""
    query = request.GET.get('q', '').strip()
    students = StudentProfile.objects.select_related('user').order_by('student_id')
    if query:
        students = students.filter(
            Q(student_id__icontains=query)
            | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query)
            | Q(program__icontains=query)
        )

    if request.GET.get('export') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="student_roster.csv"'
        writer = csv.writer(response)
        writer.writerow(['Student ID', 'Last Name', 'First Name', 'Email', 'Program', 'Year', 'Semester', 'Status'])
        for st in students:
            writer.writerow([
                _csv_safe(st.student_id),
                _csv_safe(st.user.last_name),
                _csv_safe(st.user.first_name),
                _csv_safe(st.user.email),
                _csv_safe(st.program),
                st.year_level,
                st.semester,
                'Active' if st.is_active else 'Inactive',
            ])
        return response

    paginator = Paginator(students, 50)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'accounts/registrar_roster.html', {
        'students': page_obj,
        'page_obj': page_obj,
        'query': query,
    })


@role_required('dept_head', 'system_admin', 'admin')
def dept_head_dashboard(request):
    """Department Head overview of department faculty, courses, and sections."""
    dept_profile = getattr(request.user, 'dept_head_profile', None)
    dept_name = dept_profile.department if dept_profile else ''

    courses = Course.objects.all()
    sections = Section.objects.filter(is_active=True).select_related('course', 'teacher__user')
    teachers = TeacherProfile.objects.filter(is_active=True).select_related('user')

    if dept_name:
        courses = courses.filter(department__iexact=dept_name)
        sections = sections.filter(course__department__iexact=dept_name)
        teachers = teachers.filter(department__iexact=dept_name)

    return render(request, 'accounts/dept_head_dashboard.html', {
        'dept_name': dept_name or 'All Departments',
        'courses': courses,
        'sections': sections,
        'teachers': teachers,
    })


@role_required('system_admin', 'admin')
def admin_portal_dashboard(request):
    """System Administrator portal overview."""
    role_counts = User.objects.values('user_type').annotate(total=Count('id')).order_by('user_type')
    return render(request, 'accounts/admin_dashboard.html', {
        'total_users': User.objects.count(),
        'pending_regs_count': PendingRegistration.objects.filter(status='pending').count(),
        'active_courses': Course.objects.filter(is_active=True).count(),
        'active_sections': Section.objects.filter(is_active=True).count(),
        'active_enrollments': Enrollment.objects.filter(status='enrolled').count(),
        'open_tickets': MaintenanceTicket.objects.exclude(status='resolved').count(),
        'role_counts': role_counts,
    })


@login_required
def profile_settings(request):
    """Allow any user to update contact details and change password."""
    profile_form = ProfileUpdateForm(instance=request.user)
    pw_form = PasswordChangeForm(user=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_profile':
            profile_form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, 'Profile updated.')
                return redirect('profile_settings')
        elif action == 'change_password':
            pw_form = PasswordChangeForm(user=request.user, data=request.POST)
            if pw_form.is_valid():
                user = pw_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password changed successfully.')
                return redirect('profile_settings')

    return render(request, 'accounts/profile_settings.html', {
        'profile_form': profile_form,
        'pw_form': pw_form,
    })


def register_step1_code(request):
    """Step 1: Validate code."""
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
    """Step 2: Complete registration."""
    code_str = request.session.get('registration_code')
    if not code_str:
        messages.error(request, 'Enter a valid code first.')
        return redirect('register_step1_code')

    try:
        reg_code = RegistrationCode.objects.get(code=code_str)
        if not reg_code.is_valid():
            del request.session['registration_code']
            messages.error(request, f'Registration code is {reg_code.status}.')
            return redirect('register_step1_code')
    except RegistrationCode.DoesNotExist:
        del request.session['registration_code']
        return redirect('register_step1_code')

    if request.method == 'POST':
        form = StudentRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            form.save(registration_code=reg_code)
            del request.session['registration_code']
            messages.success(request, 'Registration submitted! Please wait for Registrar approval before signing in.')
            return redirect('login')
    else:
        initial = {}
        if reg_code.assigned_email:
            initial['email'] = reg_code.assigned_email
        form = StudentRegistrationForm(initial=initial)

    return render(request, 'accounts/register_form.html', {'form': form, 'code': code_str, 'user_type': 'student'})
