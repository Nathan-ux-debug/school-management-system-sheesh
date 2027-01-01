import json
from datetime import timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from accounts.models import (
    GuardianProfile,
    RegistrarProfile,
    StudentProfile,
    TeacherProfile,
    User,
)
from campus.models import Announcement, Notification
from enrollment.models import AcademicTerm, Course, Enrollment, Room, Section
from finance.models import AccountHold, FeeSchedule
from finance.services import generate_term_invoice, record_payment
from grading.models import Assessment, AssessmentCategory, Grade, GradingSystem


def _get_or_create_user(username, user_type, first_name, last_name, email, password='DemoPassword123!'):
    user, created = User.objects.get_or_create(
        username=username,
        defaults={
            'user_type': user_type,
            'first_name': first_name,
            'last_name': last_name,
            'email': email,
        },
    )
    if created:
        user.set_password(password)
        user.save(update_fields=['password'])
    return user


class Command(BaseCommand):
    """Idempotently seed a demo school dataset across accounts, enrollment, finance, grading, and campus."""

    help = 'Seed idempotent demo data for the school management system.'

    @transaction.atomic
    def handle(self, *args, **options):
        today = timezone.localdate()
        school_year = '2026-2027'
        semester = 1

        registrar_user = _get_or_create_user(
            'demo_registrar', 'registrar', 'Elena', 'Reyes', 'registrar@demo.edu'
        )
        RegistrarProfile.objects.get_or_create(
            user=registrar_user,
            defaults={'employee_id': 'EMP-REG-DEMO', 'hire_date': today},
        )

        teacher_user = _get_or_create_user(
            'demo_teacher', 'teacher', 'Marco', 'Santos', 'msantos@demo.edu'
        )
        teacher, _ = TeacherProfile.objects.get_or_create(
            user=teacher_user,
            defaults={
                'employee_id': 'EMP-TCH-DEMO',
                'department': 'CS',
                'specialization': 'Computer Science',
                'hire_date': today,
            },
        )

        student1_user = _get_or_create_user(
            'demo_student1', 'student', 'Ana', 'Cruz', 'ana.cruz@demo.edu'
        )
        student1, _ = StudentProfile.objects.get_or_create(
            user=student1_user,
            defaults={
                'student_id': '2026-DEMO-01',
                'program': 'BS CS',
                'year_level': 1,
                'semester': semester,
                'enrollment_date': today,
            },
        )

        student2_user = _get_or_create_user(
            'demo_student2', 'student', 'Luis', 'Garcia', 'luis.garcia@demo.edu'
        )
        student2, _ = StudentProfile.objects.get_or_create(
            user=student2_user,
            defaults={
                'student_id': '2026-DEMO-02',
                'program': 'BS CS',
                'year_level': 1,
                'semester': semester,
                'enrollment_date': today,
            },
        )

        guardian_user = _get_or_create_user(
            'demo_guardian', 'guardian', 'Rosa', 'Cruz', 'rosa.cruz@demo.edu'
        )
        guardian, _ = GuardianProfile.objects.get_or_create(
            user=guardian_user,
            defaults={'relationship': 'Mother'},
        )
        guardian.students.add(student1)

        term, _ = AcademicTerm.objects.get_or_create(
            school_year=school_year,
            semester=semester,
            defaults={
                'name': f'{school_year} First Semester',
                'start_date': today,
                'end_date': today + timedelta(days=120),
                'is_current': True,
                'is_enrollment_open': True,
            },
        )

        Room.objects.get_or_create(
            code='RM-101',
            defaults={'name': 'CS Lecture Hall', 'building': 'Main', 'capacity': 40, 'room_type': 'lecture'},
        )

        cs101, _ = Course.objects.get_or_create(
            course_code='DEMO-CS101',
            defaults={
                'course_name': 'Introduction to Computing',
                'units': 3,
                'department': 'CS',
                'is_active': True,
            },
        )

        section, _ = Section.objects.get_or_create(
            course=cs101,
            section_code='A',
            school_year=school_year,
            semester=semester,
            defaults={
                'teacher': teacher,
                'term': term,
                'schedule': 'MWF 09:00-10:00',
                'room': 'RM-101',
                'max_students': 40,
                'is_active': True,
            },
        )

        enr1, _ = Enrollment.objects.get_or_create(
            student=student1,
            section=section,
            defaults={'status': 'enrolled'},
        )
        Enrollment.objects.get_or_create(
            student=student2,
            section=section,
            defaults={'status': 'enrolled'},
        )

        FeeSchedule.objects.get_or_create(
            program='BS CS',
            year_level=1,
            semester=semester,
            school_year=school_year,
            defaults={
                'tuition_per_unit': Decimal('1500.00'),
                'misc_amount': Decimal('2000.00'),
                'is_active': True,
            },
        )

        inv1 = generate_term_invoice(student1, school_year, semester)
        if not inv1.payments.exists():
            record_payment(
                invoice=inv1,
                amount=Decimal('3000.00'),
                payment_method='cash',
                reference_number='DEMO-OR-001',
                recorded_by=registrar_user,
                notes='Demo partial payment',
            )

        AccountHold.objects.get_or_create(
            student=student2,
            hold_type='tuition',
            reason='Demo unpaid balance hold',
            is_active=True,
            defaults={
                'blocks_enrollment': True,
                'blocks_grades': True,
                'placed_by': registrar_user,
            },
        )

        gs, _ = GradingSystem.objects.get_or_create(
            section=section,
            defaults={
                'passing_grade': Decimal('75.00'),
                'grading_scale': json.dumps({'A': [90, 100], 'B': [80, 89.99], 'C': [70, 79.99], 'D': [60, 69.99], 'F': [0, 59.99]}),
            },
        )
        cat, _ = AssessmentCategory.objects.get_or_create(
            grading_system=gs,
            name='Quizzes',
            defaults={'weight': Decimal('100.00')},
        )
        quiz1, _ = Assessment.objects.get_or_create(
            category=cat,
            title='Demo Quiz 1',
            defaults={
                'max_points': Decimal('100.00'),
                'is_published': True,
                'created_by': teacher_user,
            },
        )
        Grade.objects.get_or_create(
            assessment=quiz1,
            enrollment=enr1,
            defaults={
                'score': Decimal('92.00'),
                'graded_by': teacher_user,
                'graded_at': timezone.now(),
            },
        )

        Announcement.objects.get_or_create(
            title='Welcome to Demo School Term',
            defaults={
                'body': 'Classes for 2026-2027 First Semester are now open.',
                'audience': 'all',
                'is_pinned': True,
                'author': registrar_user,
            },
        )
        Notification.objects.get_or_create(
            recipient=student1_user,
            title='Welcome to School Portal',
            defaults={
                'message': 'Your demo student account is active.',
                'category': 'account',
            },
        )

        self.stdout.write(self.style.SUCCESS('Demo school data seeded successfully.'))
