from datetime import time
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from accounts.models import StudentProfile, TeacherProfile, User
from enrollment.models import AcademicTerm, Course, Enrollment, Room, Section, SectionScheduleSlot
from enrollment.services import check_enrollment_eligibility


class EnrollmentTests(TestCase):
    def setUp(self):
        self.teacher_user = User.objects.create_user(username='prof', password='Password123!', user_type='teacher')
        self.teacher = TeacherProfile.objects.create(
            user=self.teacher_user, employee_id='T-10', department='CS', specialization='Systems', hire_date=timezone.localdate()
        )
        self.student_user = User.objects.create_user(username='stu1', password='Password123!', user_type='student')
        self.student = StudentProfile.objects.create(
            user=self.student_user, student_id='2026-01', program='BS CS', year_level=1, semester=1, enrollment_date=timezone.localdate()
        )
        self.cs101 = Course.objects.create(course_code='CS101', course_name='Intro CS', units=3, department='CS')
        self.cs102 = Course.objects.create(course_code='CS102', course_name='Data Structures', units=3, department='CS')
        self.cs102.prerequisites.add(self.cs101)

        self.sec101 = Section.objects.create(
            course=self.cs101, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MWF 9:00-10:00', max_students=1,
        )
        self.sec102 = Section.objects.create(
            course=self.cs102, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='TTH 10:00-11:30', max_students=30,
        )

    def test_prerequisite_capacity_and_drop(self):
        self.client.force_login(self.student_user)

        # Cannot enroll in CS102 without completing CS101
        self.client.post(reverse('student_enroll', args=[self.sec102.id]))
        self.assertFalse(Enrollment.objects.filter(student=self.student, section=self.sec102).exists())

        # Can enroll in CS101
        self.client.post(reverse('student_enroll', args=[self.sec101.id]))
        enr = Enrollment.objects.get(student=self.student, section=self.sec101)
        self.assertEqual(enr.status, 'enrolled')

        # Second student blocked due to max_students=1
        s2_user = User.objects.create_user(username='stu2', password='Password123!', user_type='student')
        s2 = StudentProfile.objects.create(
            user=s2_user, student_id='2026-02', program='BS CS', year_level=1, semester=1, enrollment_date=timezone.localdate()
        )
        self.client.force_login(s2_user)
        self.client.post(reverse('student_enroll', args=[self.sec101.id]))
        self.assertFalse(Enrollment.objects.filter(student=s2, section=self.sec101).exists())

        # Complete CS101 -> now stu1 can enroll in CS102
        enr.status = 'completed'
        enr.remarks = 'Passed'
        enr.save()
        self.client.force_login(self.student_user)
        self.client.post(reverse('student_enroll', args=[self.sec102.id]))
        enr2 = Enrollment.objects.get(student=self.student, section=self.sec102)
        self.assertEqual(enr2.status, 'enrolled')

        # Drop CS102
        self.client.post(reverse('student_drop', args=[enr2.id]))
        enr2.refresh_from_db()
        self.assertEqual(enr2.status, 'dropped')

    def test_back_to_back_slots_do_not_conflict(self):
        AcademicTerm.objects.create(school_year='2026-2027', semester=1, is_current=True)
        room = Room.objects.create(code='RM-101', building='Main', capacity=40)
        math101 = Course.objects.create(course_code='MATH101', course_name='Calculus I', units=3, department='Math')
        sec_a = Section.objects.create(
            course=math101, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MON 09:00-10:00', max_students=30,
        )
        eng101 = Course.objects.create(course_code='ENG101', course_name='Composition', units=3, department='English')
        sec_b = Section.objects.create(
            course=eng101, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MON 10:00-11:00', max_students=30,
        )

        slot_a = SectionScheduleSlot(
            section=sec_a, day_of_week='MON', start_time=time(9, 0), end_time=time(10, 0), room=room
        )
        slot_a.full_clean()
        slot_a.save()

        slot_b = SectionScheduleSlot(
            section=sec_b, day_of_week='MON', start_time=time(10, 0), end_time=time(11, 0), room=room
        )
        slot_b.full_clean()
        slot_b.save()

        Enrollment.objects.create(student=self.student, section=sec_a, status='enrolled')
        eligible, reason = check_enrollment_eligibility(self.student, sec_b)
        self.assertTrue(eligible, reason)

    def test_overlapping_student_enrollment_rejected(self):
        room1 = Room.objects.create(code='RM-201', capacity=40)
        room2 = Room.objects.create(code='RM-202', capacity=40)
        teacher2_user = User.objects.create_user(username='prof2', password='Password123!', user_type='teacher')
        teacher2 = TeacherProfile.objects.create(
            user=teacher2_user, employee_id='T-20', department='CS', specialization='AI', hire_date=timezone.localdate()
        )
        c1 = Course.objects.create(course_code='PHYS101', course_name='Physics I', units=3, department='Physics')
        c2 = Course.objects.create(course_code='CHEM101', course_name='Chemistry I', units=3, department='Chem')
        sec_a = Section.objects.create(
            course=c1, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='MON 09:00-10:30', max_students=30,
        )
        sec_b = Section.objects.create(
            course=c2, section_code='A', teacher=teacher2,
            school_year='2026-2027', semester=1, schedule='MON 10:00-11:30', max_students=30,
        )
        SectionScheduleSlot.objects.create(
            section=sec_a, day_of_week='MON', start_time=time(9, 0), end_time=time(10, 30), room=room1
        )
        SectionScheduleSlot.objects.create(
            section=sec_b, day_of_week='MON', start_time=time(10, 0), end_time=time(11, 30), room=room2
        )

        Enrollment.objects.create(student=self.student, section=sec_a, status='enrolled')
        eligible, reason = check_enrollment_eligibility(self.student, sec_b)
        self.assertFalse(eligible)
        self.assertIn('conflict', reason.lower())

    def test_room_and_teacher_slot_conflict_rejected(self):
        room = Room.objects.create(code='RM-301', capacity=40)
        other_room = Room.objects.create(code='RM-302', capacity=40)
        teacher2_user = User.objects.create_user(username='prof3', password='Password123!', user_type='teacher')
        teacher2 = TeacherProfile.objects.create(
            user=teacher2_user, employee_id='T-30', department='CS', specialization='DB', hire_date=timezone.localdate()
        )
        c1 = Course.objects.create(course_code='BIO101', course_name='Biology', units=3, department='Bio')
        c2 = Course.objects.create(course_code='HIST101', course_name='History', units=3, department='Hist')
        sec_a = Section.objects.create(
            course=c1, section_code='A', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='TUE 09:00-10:30', max_students=30,
        )
        sec_b_diff_teacher = Section.objects.create(
            course=c2, section_code='A', teacher=teacher2,
            school_year='2026-2027', semester=1, schedule='TUE 10:00-11:30', max_students=30,
        )
        sec_c_same_teacher = Section.objects.create(
            course=c2, section_code='B', teacher=self.teacher,
            school_year='2026-2027', semester=1, schedule='TUE 10:00-11:30', max_students=30,
        )

        SectionScheduleSlot.objects.create(
            section=sec_a, day_of_week='TUE', start_time=time(9, 0), end_time=time(10, 30), room=room
        )

        room_conflict_slot = SectionScheduleSlot(
            section=sec_b_diff_teacher, day_of_week='TUE', start_time=time(10, 0), end_time=time(11, 30), room=room
        )
        with self.assertRaises(ValidationError):
            room_conflict_slot.full_clean()

        teacher_conflict_slot = SectionScheduleSlot(
            section=sec_c_same_teacher, day_of_week='TUE', start_time=time(10, 0), end_time=time(11, 30), room=other_room
        )
        with self.assertRaises(ValidationError):
            teacher_conflict_slot.full_clean()

    def test_student_timetable_view(self):
        room = Room.objects.create(code='RM-401', capacity=40)
        SectionScheduleSlot.objects.create(
            section=self.sec101, day_of_week='MON', start_time=time(9, 0), end_time=time(10, 0), room=room
        )
        Enrollment.objects.create(student=self.student, section=self.sec101, status='enrolled')
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('student_timetable'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CS101 - A')
        self.assertContains(response, 'RM-401')

    def test_inactive_section_slots_do_not_block_and_create_enforces_conflicts(self):
        term1 = AcademicTerm.objects.create(school_year='2026-2027', semester=1, is_current=True)
        term2 = AcademicTerm.objects.create(school_year='2026-2027', semester=2, is_current=False)
        room = Room.objects.create(code='RM-501', capacity=40)
        c1 = Course.objects.create(course_code='ART101', course_name='Art', units=3, department='Arts')
        c2 = Course.objects.create(course_code='MUS101', course_name='Music', units=3, department='Arts')
        inactive_sec = Section.objects.create(
            course=c1, section_code='X', teacher=self.teacher, term=term1,
            school_year='2026-2027', semester=1, schedule='WED 09:00-10:00', max_students=30, is_active=False,
        )
        active_sec = Section.objects.create(
            course=c2, section_code='A', teacher=self.teacher, term=term1,
            school_year='2026-2027', semester=1, schedule='WED 09:00-10:00', max_students=30, is_active=True,
        )
        other_term_sec = Section.objects.create(
            course=c2, section_code='B', teacher=self.teacher, term=term2,
            school_year='2026-2027', semester=1, schedule='WED 09:00-10:00', max_students=30, is_active=True,
        )

        SectionScheduleSlot.objects.create(
            section=inactive_sec, day_of_week='WED', start_time=time(9, 0), end_time=time(10, 0), room=room
        )
        active_slot = SectionScheduleSlot.objects.create(
            section=active_sec, day_of_week='WED', start_time=time(9, 0), end_time=time(10, 0), room=room
        )
        self.assertIsNotNone(active_slot.pk)

        other_term_slot = SectionScheduleSlot.objects.create(
            section=other_term_sec, day_of_week='WED', start_time=time(9, 0), end_time=time(10, 0), room=room
        )
        self.assertIsNotNone(other_term_slot.pk)

        teacher2_user = User.objects.create_user(username='prof_c', password='Password123!', user_type='teacher')
        teacher2 = TeacherProfile.objects.create(
            user=teacher2_user, employee_id='T-50', department='Arts', specialization='Design', hire_date=timezone.localdate()
        )
        conflicting_sec = Section.objects.create(
            course=c1, section_code='Y', teacher=teacher2, term=term1,
            school_year='2026-2027', semester=1, schedule='WED 09:00-10:00', max_students=30, is_active=True,
        )
        with self.assertRaises(ValidationError):
            SectionScheduleSlot.objects.create(
                section=conflicting_sec, day_of_week='WED', start_time=time(9, 0), end_time=time(10, 0), room=room
            )

    def test_section_roster_csv_escapes_formulas(self):
        self.student_user.first_name = '=CMD()'
        self.student_user.last_name = '+Evil'
        self.student_user.save(update_fields=['first_name', 'last_name'])
        Enrollment.objects.create(student=self.student, section=self.sec101, status='enrolled', remarks='@test')
        self.client.force_login(self.teacher_user)
        resp = self.client.get(reverse('section_roster', args=[self.sec101.id]) + '?export=csv')
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode()
        self.assertIn("'=CMD()", body)
        self.assertIn("'+Evil", body)
        self.assertIn("'@test", body)
