"""
Management command to seed Stage 2 academic sample data in college_users
(subjects, exams, marks, attendance, student skills, and teacher messages).

Does not modify Stage 1 code or data. Run `python manage.py seed_data` first
if the database has no users yet.

Usage:
    python manage.py seed_stage2
"""

from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from college_admin.models import StudentProfile, TeacherProfile
from college_users.models import (
    Attendance,
    Exam,
    Mark,
    StudentSkill,
    Subject,
    TeacherMessage,
)


class Command(BaseCommand):
    help = 'Seed Stage 2 sample data (subjects, exams, marks, attendance, skills, messages).'

    def handle(self, *args, **options):
        teachers = list(TeacherProfile.objects.select_related('user').order_by('employee_id'))
        students = list(StudentProfile.objects.select_related('user').order_by('roll_number'))

        if not teachers or not students:
            self.stdout.write(self.style.WARNING(
                'No teachers or students found. Run "python manage.py seed_data" first.'
            ))
            return

        t1 = teachers[0]
        t2 = teachers[1] if len(teachers) > 1 else teachers[0]
        t3 = teachers[2] if len(teachers) > 2 else teachers[0]

        # 1. Subjects
        s1, _ = Subject.objects.get_or_create(
            code='CS401',
            defaults={'name': 'Data Structures & Algorithms', 'teacher': t1},
        )
        s2, _ = Subject.objects.get_or_create(
            code='EC402',
            defaults={'name': 'Digital Electronics', 'teacher': t2},
        )
        s3, _ = Subject.objects.get_or_create(
            code='MA403',
            defaults={'name': 'Discrete Mathematics', 'teacher': t3},
        )

        # 2. Exams
        today = timezone.localdate()
        e1, _ = Exam.objects.get_or_create(
            name='Internal Exam 1',
            defaults={'date': today - timedelta(days=20), 'maximum_marks': 50},
        )
        e2, _ = Exam.objects.get_or_create(
            name='Midterm Examination',
            defaults={'date': today - timedelta(days=5), 'maximum_marks': 100},
        )

        # 3. Marks (sample for first 4 students)
        for idx, student in enumerate(students[:4]):
            Mark.objects.get_or_create(
                student=student,
                subject=s1,
                exam=e1,
                defaults={'marks_obtained': Decimal(str(38 + idx * 2)), 'entered_by': t1.user},
            )
            Mark.objects.get_or_create(
                student=student,
                subject=s2,
                exam=e1,
                defaults={'marks_obtained': Decimal(str(35 + idx * 3)), 'entered_by': t2.user},
            )
            Mark.objects.get_or_create(
                student=student,
                subject=s3,
                exam=e2,
                defaults={'marks_obtained': Decimal(str(76 + idx * 4)), 'entered_by': t3.user},
            )

        # 4. Attendance (last 10 weekdays in the current/recent period)
        status_cycle = [
            Attendance.STATUS_PRESENT,
            Attendance.STATUS_PRESENT,
            Attendance.STATUS_PRESENT,
            Attendance.STATUS_LATE,
            Attendance.STATUS_ABSENT,
        ]
        # Start on day 1 of the current month so monthly summaries always have data
        month_start = today.replace(day=1)
        target_dates = []
        d = month_start
        while d <= today and len(target_dates) < 10:
            if d.weekday() < 5:
                target_dates.append(d)
            d += timedelta(days=1)
        if not target_dates:
            target_dates = [today]

        for s_idx, student in enumerate(students[:4]):
            for d_idx, att_date in enumerate(target_dates):
                Attendance.objects.get_or_create(
                    student=student,
                    date=att_date,
                    defaults={
                        'status': status_cycle[(s_idx + d_idx) % len(status_cycle)],
                        'marked_by': t1.user,
                    },
                )

        # 5. Student Skills
        skill_specs = [
            (students[0], 'Flutter', StudentSkill.LEVEL_INTERMEDIATE, 'Built mobile UI screens for College Connect.'),
            (students[0], 'Python', StudentSkill.LEVEL_ADVANCED, 'Django & data structures lab projects.'),
            (students[1], 'UI/UX Design', StudentSkill.LEVEL_INTERMEDIATE, 'Figma wireframing and prototyping.'),
        ]
        for student, name, level, desc in skill_specs:
            StudentSkill.objects.get_or_create(
                student=student,
                skill_name=name,
                defaults={'level': level, 'description': desc},
            )

        # 6. Teacher Messages
        if not TeacherMessage.objects.exists():
            msg = TeacherMessage.objects.create(
                teacher=t1,
                subject='DSA Lab Assignment Submission',
                body='Please submit your binary tree lab record by Friday morning.',
            )
            msg.students.set(students[:3])

        self.stdout.write(self.style.SUCCESS('Stage 2 sample data seeded successfully!'))
        self.stdout.write(f'  Subjects: {Subject.objects.count()}')
        self.stdout.write(f'  Exams: {Exam.objects.count()}')
        self.stdout.write(f'  Marks: {Mark.objects.count()}')
        self.stdout.write(f'  Attendance: {Attendance.objects.count()}')
        self.stdout.write(f'  Skills: {StudentSkill.objects.count()}')
        self.stdout.write(f'  Teacher Messages: {TeacherMessage.objects.count()}')
