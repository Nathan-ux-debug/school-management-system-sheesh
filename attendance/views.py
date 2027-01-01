from datetime import datetime, timedelta
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from accounts.decorators import role_required
from campus.services import notify_user
from enrollment.models import Enrollment, Section
from .models import AttendanceRecord, AttendanceSession


def _teacher_sections(user):
    if user.has_role('registrar', 'dept_head', 'system_admin', 'admin'):
        return Section.objects.filter(is_active=True).select_related('course', 'teacher__user')
    return user.teacher_profile.sections.filter(is_active=True).select_related('course')


def _sync_session_records(session):
    """Ensure every active enrolled student in the section has an AttendanceRecord."""
    enrollments = Enrollment.objects.filter(section=session.section, status='enrolled')
    existing_ids = set(session.records.values_list('enrollment_id', flat=True))
    missing = [
        AttendanceRecord(session=session, enrollment=enr, status='absent', check_in_method='manual')
        for enr in enrollments if enr.id not in existing_ids
    ]
    if missing:
        AttendanceRecord.objects.bulk_create(missing)


@role_required('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def attendance_teacher_home(request):
    """List sections, recent attendance sessions, and create new attendance sessions."""
    sections = _teacher_sections(request.user)

    if request.method == 'POST':
        section_id = request.POST.get('section_id')
        date_str = request.POST.get('date')
        start_str = request.POST.get('start_time')
        end_str = request.POST.get('end_time')
        notes = request.POST.get('notes', '').strip()

        section = get_object_or_404(sections, pk=section_id)
        try:
            grace_minutes = int(request.POST.get('grace_minutes') or 15)
            if grace_minutes < 0:
                raise ValueError('Grace minutes cannot be negative.')
            date_val = datetime.strptime(date_str or '', '%Y-%m-%d').date()
            start_val = datetime.strptime(start_str or '', '%H:%M').time()
            end_val = datetime.strptime(end_str or '', '%H:%M').time()
            if end_val <= start_val:
                raise ValueError('End time must be after start time.')
            tz = timezone.get_current_timezone()
            open_dt = timezone.make_aware(datetime.combine(date_val, start_val), tz)
            close_dt = open_dt + timedelta(minutes=grace_minutes)

            session = AttendanceSession.objects.create(
                section=section,
                date=date_val,
                start_time=start_val,
                end_time=end_val,
                attendance_open=open_dt,
                attendance_close=close_dt,
                notes=notes,
                created_by=request.user,
            )
            _sync_session_records(session)
            messages.success(request, f'Attendance session created for {section}.')
            return redirect('attendance_session_detail', session_id=session.id)
        except (ValueError, IntegrityError) as exc:
            messages.error(request, f'Could not create session: {exc}')

    sessions = AttendanceSession.objects.filter(section__in=sections).select_related('section__course').order_by('-date', '-start_time')[:30]
    today = timezone.localdate().isoformat()
    return render(request, 'attendance/teacher_home.html', {
        'sections': sections,
        'sessions': sessions,
        'today': today,
    })


@role_required('teacher', 'registrar', 'dept_head', 'system_admin', 'admin')
def attendance_session_detail(request, session_id):
    """Mark attendance in bulk, approve excuses, or run quick ID/biometric check-in."""
    sections = _teacher_sections(request.user)
    session = get_object_or_404(
        AttendanceSession.objects.select_related('section__course', 'section__teacher__user'),
        pk=session_id,
        section__in=sections,
    )
    _sync_session_records(session)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'checkin':
            identifier = request.POST.get('identifier', '').strip()
            record = session.records.select_related('enrollment__student__user').filter(
                Q(enrollment__student__student_id__iexact=identifier)
                | Q(enrollment__student__user__biometric_id__iexact=identifier)
            ).first()
            if not record:
                messages.error(request, f'No enrolled student matched ID/Biometric "{identifier}".')
            else:
                method = 'biometric' if record.enrollment.student.user.biometric_id == identifier else 'id_card'
                now = timezone.now()
                if now <= session.attendance_close:
                    record.mark_present(method=method)
                    messages.success(request, f'{record.enrollment.student.user.get_full_name()} marked Present.')
                else:
                    record.mark_late(method=method)
                    messages.warning(request, f'{record.enrollment.student.user.get_full_name()} marked Late.')
            return redirect('attendance_session_detail', session_id=session.id)

        elif action == 'save_roll_call':
            valid_statuses = {c[0] for c in AttendanceRecord.STATUS_CHOICES}
            updated_enrollments = []
            for record in session.records.select_related('enrollment__student__user'):
                new_status = request.POST.get(f'status_{record.id}')
                if new_status in valid_statuses and new_status != record.status:
                    record.status = new_status
                    record.check_in_method = 'manual'
                    if new_status in ('present', 'late') and not record.check_in_time:
                        record.check_in_time = timezone.now()
                    if new_status == 'excused':
                        record.excuse_approved_by = request.user
                    record.save()
                    updated_enrollments.append(record.enrollment)

            seen_enrollment_ids = set()
            for enr in updated_enrollments:
                if enr.id in seen_enrollment_ids:
                    continue
                seen_enrollment_ids.add(enr.id)
                recs = AttendanceRecord.objects.filter(enrollment=enr)
                total = recs.count()
                if total > 0:
                    attended = recs.filter(status__in=('present', 'late', 'excused')).count()
                    rate = (attended / total) * 100
                    if rate < 80.0:
                        notify_user(
                            enr.student.user,
                            'Low Attendance Warning',
                            f'Your attendance in {session.section.course.course_code} is {rate:.1f}% (below 80%).',
                            category='attendance',
                            link_url=reverse('student_attendance'),
                        )

            messages.success(request, 'Attendance roll call saved.')
            return redirect('attendance_session_detail', session_id=session.id)

        elif action == 'approve_excuse':
            record = get_object_or_404(AttendanceRecord, pk=request.POST.get('record_id'), session=session)
            record.status = 'excused'
            record.excuse_approved_by = request.user
            record.save(update_fields=['status', 'excuse_approved_by', 'updated_at'])
            messages.success(request, f'Excuse approved for {record.enrollment.student.user.get_full_name()}.')
            return redirect('attendance_session_detail', session_id=session.id)

    records = session.records.select_related('enrollment__student__user', 'excuse_approved_by').order_by('enrollment__student__user__last_name')
    counts = {
        'present': records.filter(status='present').count(),
        'late': records.filter(status='late').count(),
        'absent': records.filter(status='absent').count(),
        'excused': records.filter(status='excused').count(),
    }
    return render(request, 'attendance/session_detail.html', {
        'session': session,
        'records': records,
        'counts': counts,
    })


@role_required('student')
def student_attendance(request):
    """Student attendance summary per course and excuse note submission."""
    student = request.user.student_profile

    if request.method == 'POST':
        record = get_object_or_404(
            AttendanceRecord,
            pk=request.POST.get('record_id'),
            enrollment__student=student,
        )
        note = request.POST.get('excuse_note', '').strip()
        if note:
            record.excuse_note = note
            record.save(update_fields=['excuse_note', 'updated_at'])
            messages.success(request, 'Excuse note submitted for instructor review.')
        return redirect('student_attendance')

    enrollments = Enrollment.objects.filter(
        student=student,
        status='enrolled',
    ).select_related('section__course', 'section__teacher__user')

    course_summaries = []
    for enr in enrollments:
        recs = AttendanceRecord.objects.filter(enrollment=enr).select_related('session').order_by('-session__date')
        total = recs.count()
        present = recs.filter(status='present').count()
        late = recs.filter(status='late').count()
        excused = recs.filter(status='excused').count()
        absent = recs.filter(status='absent').count()
        attended = present + late + excused
        rate = round((attended / total) * 100, 1) if total else 100.0
        course_summaries.append({
            'enrollment': enr,
            'total': total,
            'present': present,
            'late': late,
            'excused': excused,
            'absent': absent,
            'rate': rate,
            'low_attendance': total > 0 and rate < 80.0,
            'records': recs[:15],
        })

    return render(request, 'attendance/student_attendance.html', {
        'student': student,
        'course_summaries': course_summaries,
    })
