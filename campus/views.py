from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from accounts.decorators import role_required
from accounts.models import StudentProfile, User
from enrollment.models import Section
from .models import Announcement, ClinicVisit, MaintenanceTicket, Notification, SecurityLog


@login_required
def announcements_list(request):
    """View school/section announcements; teachers and admins can post notices."""
    can_post = request.user.has_role('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')

    if request.method == 'POST' and can_post:
        title = request.POST.get('title', '').strip()
        body = request.POST.get('body', '').strip()
        audience = request.POST.get('audience', 'all')
        section_id = request.POST.get('section_id') or None
        section = Section.objects.filter(pk=section_id).first() if section_id else None
        if title and body:
            Announcement.objects.create(
                title=title,
                body=body,
                audience=audience,
                section=section,
                is_pinned=request.POST.get('is_pinned') == 'on',
                author=request.user,
            )
            messages.success(request, 'Announcement published.')
        return redirect('announcements_list')

    qs = Announcement.objects.select_related('author', 'section__course')
    if request.user.user_type == 'student':
        student_sections = Section.objects.filter(
            enrollments__student=request.user.student_profile,
            enrollments__status='enrolled',
        )
        qs = qs.filter(
            Q(section__isnull=True, audience__in=['all', 'students'])
            | Q(section__in=student_sections)
        )
    elif request.user.user_type == 'teacher':
        qs = qs.filter(audience__in=['all', 'teachers']) | qs.filter(section__teacher=request.user.teacher_profile)

    sections = Section.objects.filter(is_active=True).select_related('course') if can_post else Section.objects.none()
    return render(request, 'campus/announcements.html', {
        'announcements': qs.distinct(),
        'can_post': can_post,
        'sections': sections,
    })


@role_required('clinic', 'system_admin', 'admin')
def clinic_dashboard(request):
    """School clinic visit log & student lookup."""
    if request.method == 'POST':
        id_num = request.POST.get('id_number', '').strip()
        patient_name = request.POST.get('patient_name', '').strip()
        patient = None
        if id_num:
            sp = StudentProfile.objects.filter(student_id__iexact=id_num).select_related('user').first()
            if sp:
                patient = sp.user
                if not patient_name:
                    patient_name = sp.user.get_full_name()
        if patient_name and request.POST.get('chief_complaint', '').strip():
            ClinicVisit.objects.create(
                patient=patient,
                patient_name=patient_name,
                id_number=id_num,
                chief_complaint=request.POST.get('chief_complaint', '').strip(),
                vitals_notes=request.POST.get('vitals_notes', '').strip(),
                treatment_given=request.POST.get('treatment_given', '').strip(),
                disposition=request.POST.get('disposition', 'returned'),
                attended_by=request.user,
            )
            messages.success(request, f'Clinic visit logged for {patient_name}.')
        return redirect('clinic_dashboard')

    visits = ClinicVisit.objects.select_related('attended_by').all()[:40]
    return render(request, 'campus/clinic_dashboard.html', {'visits': visits})


@role_required('security', 'system_admin', 'admin')
def security_dashboard(request):
    """Campus gate log, visitor tracking, ID check, and security incidents."""
    verified_user = None
    query_id = request.GET.get('verify_id', '').strip()
    if query_id:
        sp = StudentProfile.objects.filter(student_id__iexact=query_id).select_related('user').first()
        if sp:
            verified_user = sp.user
        else:
            verified_user = User.objects.filter(Q(biometric_id__iexact=query_id) | Q(username__iexact=query_id)).first()

    if request.method == 'POST':
        person_name = request.POST.get('person_name', '').strip()
        details = request.POST.get('details', '').strip()
        if person_name and details:
            SecurityLog.objects.create(
                log_type=request.POST.get('log_type', 'visitor'),
                person_name=person_name,
                id_number=request.POST.get('id_number', '').strip(),
                location=request.POST.get('location', 'Main Gate').strip(),
                details=details,
                logged_by=request.user,
            )
            messages.success(request, 'Security log entry recorded.')
        return redirect('security_dashboard')

    logs = SecurityLog.objects.select_related('logged_by').all()[:40]
    return render(request, 'campus/security_dashboard.html', {
        'logs': logs,
        'query_id': query_id,
        'verified_user': verified_user,
    })


@login_required
def maintenance_dashboard(request):
    """Maintenance work order board (staff can report tickets; maintenance/admins can resolve)."""
    is_maintenance = request.user.has_role('maintenance', 'system_admin', 'admin')

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_ticket':
            title = request.POST.get('title', '').strip()
            location = request.POST.get('location', '').strip()
            description = request.POST.get('description', '').strip()
            if title and location and description:
                MaintenanceTicket.objects.create(
                    title=title,
                    location=location,
                    category=request.POST.get('category', 'general'),
                    priority=request.POST.get('priority', 'medium'),
                    description=description,
                    reported_by=request.user,
                )
                messages.success(request, 'Maintenance ticket submitted.')
        elif action == 'update_ticket' and is_maintenance:
            ticket = get_object_or_404(MaintenanceTicket, pk=request.POST.get('ticket_id'))
            ticket.status = request.POST.get('status', ticket.status)
            ticket.resolution_notes = request.POST.get('resolution_notes', '').strip()
            ticket.assigned_to = request.user
            ticket.save()
            messages.success(request, f'Ticket "{ticket.title}" updated.')
        return redirect('maintenance_dashboard')

    tickets = MaintenanceTicket.objects.select_related('reported_by', 'assigned_to').all()
    if not is_maintenance:
        tickets = tickets.filter(reported_by=request.user)
    return render(request, 'campus/maintenance_dashboard.html', {
        'tickets': tickets,
        'is_maintenance': is_maintenance,
    })


@role_required('system_admin', 'admin')
def campus_operations(request):
    """Unified operations summary for System Admins."""
    return render(request, 'campus/operations_overview.html', {
        'clinic_count': ClinicVisit.objects.count(),
        'security_count': SecurityLog.objects.count(),
        'open_tickets': MaintenanceTicket.objects.exclude(status='resolved').count(),
        'announcements_count': Announcement.objects.count(),
    })


@login_required
def notifications_list(request):
    """Display and manage the authenticated user's in-app notifications."""
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'mark_all_read':
            Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
            messages.success(request, 'All notifications marked as read.')
        elif action == 'mark_read':
            notification = get_object_or_404(
                Notification,
                pk=request.POST.get('notification_id'),
                recipient=request.user,
            )
            if not notification.is_read:
                notification.is_read = True
                notification.save(update_fields=['is_read'])
            messages.success(request, 'Notification marked as read.')
        return redirect('notifications_list')

    user_notifications = Notification.objects.filter(recipient=request.user)
    unread_count = user_notifications.filter(is_read=False).count()
    return render(request, 'campus/notifications.html', {
        'notifications': user_notifications[:50],
        'unread_count': unread_count,
    })
