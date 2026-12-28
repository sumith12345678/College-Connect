"""
Management command to seed sample users (all 6 roles) and realistic demo data
for testing College Connect Stage 1.

Usage:
    python manage.py seed_data
"""

from datetime import date, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand
from django.utils import timezone

from college_admin.decorators import ensure_role_groups, sync_user_role_group
from college_admin.models import (
    ActivityLog,
    Book,
    BookReview,
    Event,
    EventRegistration,
    FeeRecord,
    MaintenanceRequest,
    Message,
    Notification,
    PTAMeeting,
    StaffProfile,
    StudentProfile,
    TeacherProfile,
    User,
)


class Command(BaseCommand):
    help = 'Create sample users for all 6 roles and populate Stage 1 demo data (idempotent).'

    def _get_or_create_user(self, username, email, first_name, last_name, role, password, phone='', is_superuser=False, is_staff=False, is_active=True):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                'email': email,
                'first_name': first_name,
                'last_name': last_name,
                'role': role,
                'phone': phone,
                'is_superuser': is_superuser,
                'is_staff': is_staff,
                'is_active': is_active,
            },
        )
        if created:
            user.set_password(password)
            user.save()
        sync_user_role_group(user)
        return user, created

    def handle(self, *args, **options):
        today = timezone.localdate()
        groups = ensure_role_groups()

        # Assign sensible default permissions to Admin and Staff groups
        all_perms = Permission.objects.filter(content_type__app_label='college_admin')
        groups[User.ROLE_ADMIN].permissions.set(all_perms)
        groups[User.ROLE_STAFF].permissions.set(
            all_perms.filter(
                content_type__model__in=[
                    'event',
                    'eventregistration',
                    'book',
                    'bookreview',
                    'feerecord',
                    'maintenancerequest',
                    'message',
                ]
            )
        )
        groups[User.ROLE_PRINCIPAL].permissions.set(
            all_perms.filter(
                content_type__model__in=[
                    'notification',
                    'ptameeting',
                    'event',
                    'maintenancerequest',
                ]
            )
        )

        # 1. Web Role Users (Admin, Principal, Staff)
        admin_user, _ = self._get_or_create_user(
            username='admin',
            email='admin@collegeconnect.edu',
            first_name='System',
            last_name='Admin',
            role=User.ROLE_ADMIN,
            password='Admin@123',
            phone='9800000001',
            is_superuser=True,
            is_staff=True,
        )
        principal_user, _ = self._get_or_create_user(
            username='principal',
            email='principal@collegeconnect.edu',
            first_name='Dr. Meera',
            last_name='Nair',
            role=User.ROLE_PRINCIPAL,
            password='Principal@123',
            phone='9800000002',
        )
        staff_1, _ = self._get_or_create_user(
            username='staff1',
            email='staff1@collegeconnect.edu',
            first_name='Arjun',
            last_name='Menon',
            role=User.ROLE_STAFF,
            password='Staff@123',
            phone='9800000003',
        )
        staff_2, _ = self._get_or_create_user(
            username='staff2',
            email='staff2@collegeconnect.edu',
            first_name='Divya',
            last_name='Iyer',
            role=User.ROLE_STAFF,
            password='Staff@123',
            phone='9800000004',
        )

        StaffProfile.objects.get_or_create(
            user=staff_1,
            defaults={'employee_id': 'STF101', 'department': 'Administration', 'designation': 'Senior Office Staff', 'joining_date': date(2022, 6, 15)},
        )
        StaffProfile.objects.get_or_create(
            user=staff_2,
            defaults={'employee_id': 'STF102', 'department': 'Library & Student Affairs', 'designation': 'Librarian', 'joining_date': date(2023, 2, 1)},
        )

        # 2. Mobile Role Users: Teachers
        teacher_specs = [
            ('teacher1', 'anita.rao@collegeconnect.edu', 'Anita', 'Rao', 'TCH201', 'Computer Science', 'Professor', 'Ph.D. CS'),
            ('teacher2', 'rajesh.kumar@collegeconnect.edu', 'Rajesh', 'Kumar', 'TCH202', 'Electronics', 'Associate Professor', 'M.Tech ECE'),
            ('teacher3', 'priya.sharma@collegeconnect.edu', 'Priya', 'Sharma', 'TCH203', 'Mathematics', 'Assistant Professor', 'M.Sc, Ph.D.'),
        ]
        for uname, email, fn, ln, emp_id, dept, desig, qual in teacher_specs:
            t_user, _ = self._get_or_create_user(uname, email, fn, ln, User.ROLE_TEACHER, 'Teacher@123', phone='9811100001')
            TeacherProfile.objects.get_or_create(
                user=t_user,
                defaults={
                    'employee_id': emp_id,
                    'department': dept,
                    'designation': desig,
                    'qualification': qual,
                    'joining_date': date(2020, 8, 10),
                },
            )

        # 3. Mobile Role Users: Parents
        parent_1, _ = self._get_or_create_user('parent1', 'suresh.patel@example.com', 'Suresh', 'Patel', User.ROLE_PARENT, 'Parent@123', phone='9822200001')
        parent_2, _ = self._get_or_create_user('parent2', 'lakshmi.verma@example.com', 'Lakshmi', 'Verma', User.ROLE_PARENT, 'Parent@123', phone='9822200002')
        parent_3, _ = self._get_or_create_user('parent3', 'thomas.joseph@example.com', 'Thomas', 'Joseph', User.ROLE_PARENT, 'Parent@123', phone='9822200003')

        # 4. Mobile Role Users: Students (with parent links)
        student_specs = [
            ('student1', 'aarav.patel@collegeconnect.edu', 'Aarav', 'Patel', 'CS2024001', 'Computer Science', 4, '2024-2028', [parent_1]),
            ('student2', 'diya.verma@collegeconnect.edu', 'Diya', 'Verma', 'CS2024002', 'Computer Science', 4, '2024-2028', [parent_2]),
            ('student3', 'noah.joseph@collegeconnect.edu', 'Noah', 'Joseph', 'EC2024001', 'Electronics', 4, '2024-2028', [parent_3]),
            ('student4', 'sneha.patel@collegeconnect.edu', 'Sneha', 'Patel', 'EC2025002', 'Electronics', 2, '2025-2029', [parent_1]),
            ('student5', 'rohan.das@collegeconnect.edu', 'Rohan', 'Das', 'ME2024001', 'Mechanical', 4, '2024-2028', []),
        ]
        students = []
        for uname, email, fn, ln, roll, dept, sem, batch, parents in student_specs:
            s_user, _ = self._get_or_create_user(
                uname, email, fn, ln, User.ROLE_STUDENT, 'Student@123', phone='9833300001',
                is_active=(uname != 'student5'),  # One inactive user for testing login/filter
            )
            sp, _ = StudentProfile.objects.get_or_create(
                user=s_user,
                defaults={
                    'roll_number': roll,
                    'department': dept,
                    'semester': sem,
                    'batch': batch,
                    'guardian_phone': parents[0].phone if parents else '',
                },
            )
            if parents:
                sp.parents.set(parents)
            students.append(sp)

        # 5. Notifications
        if not Notification.objects.exists():
            Notification.objects.create(
                title='Welcome to Academic Semester 2026-27',
                message='Classes commence on Monday at 9:00 AM. All departments are requested to finalize timetables.',
                notification_type=Notification.TYPE_ANNOUNCEMENT,
                audience=Notification.AUDIENCE_ALL,
                sender=principal_user,
                is_published=True,
            )
            Notification.objects.create(
                title='Faculty Curriculum Review Meeting',
                message='All faculty members are requested to attend the curriculum review meeting on Friday at 3:00 PM in Conference Room 1.',
                notification_type=Notification.TYPE_TEACHER,
                audience=Notification.AUDIENCE_TEACHERS,
                sender=principal_user,
                is_published=True,
            )
            Notification.objects.create(
                title='Heavy Rain Alert — Afternoon Classes Rescheduled',
                message='Due to severe weather advisory, all afternoon lab sessions today are moved online.',
                notification_type=Notification.TYPE_URGENT,
                audience=Notification.AUDIENCE_ALL,
                sender=principal_user,
                is_urgent=True,
                is_published=True,
            )

        # 6. PTA Meetings
        if not PTAMeeting.objects.exists():
            PTAMeeting.objects.create(
                title='Semester 4 Progress & Placement Briefing',
                description='Interactive session between faculty mentors and parents regarding academic progress and upcoming placement preparation.',
                meeting_date=today + timedelta(days=10),
                meeting_time=time(10, 30),
                venue='Main Seminar Hall',
                target_department='Computer Science',
                created_by=principal_user,
                is_published=True,
                parents_notified=True,
                notified_at=timezone.now(),
            )
            PTAMeeting.objects.create(
                title='First Year Orientation PTA',
                description='Introduction to academic policies, mentorship support, and campus facilities for newly admitted students and parents.',
                meeting_date=today + timedelta(days=24),
                meeting_time=time(11, 0),
                venue='Auditorium Annex',
                target_department='All Departments',
                created_by=principal_user,
                is_published=False,
            )

        # 7. Staff Email Messages (sent history sample)
        if not Message.objects.exists():
            msg = Message.objects.create(
                sender=staff_1,
                subject='Semester Examination Registration Reminder',
                body='Dear Students,\nPlease ensure your tuition and exam fees are cleared before the end of this week to avoid late penalties.\n\nRegards,\nAdministration',
                recipient_group=Message.GROUP_STUDENTS,
                recipient_emails=', '.join(s.user.email for s in students[:4]),
                recipient_count=4,
                sent_status=Message.STATUS_SENT,
            )
            msg.recipients.set([s.user for s in students[:4]])

        # 8. Maintenance Requests
        if not MaintenanceRequest.objects.exists():
            MaintenanceRequest.objects.create(
                title='Projector Bulb Replacement',
                description='The ceiling projector in CS Lab 2 flickers frequently and needs a replacement lamp before practical exams.',
                location='Academic Block A - CS Lab 2',
                category=MaintenanceRequest.CATEGORY_IT,
                priority=MaintenanceRequest.PRIORITY_HIGH,
                status=MaintenanceRequest.STATUS_PENDING,
                submitted_by=staff_1,
            )
            MaintenanceRequest.objects.create(
                title='Water Cooler Leakage',
                description='Minor leak noticed under the drinking water dispenser near the library entrance.',
                location='Central Library - Ground Floor',
                category=MaintenanceRequest.CATEGORY_PLUMBING,
                priority=MaintenanceRequest.PRIORITY_MEDIUM,
                status=MaintenanceRequest.STATUS_IN_PROGRESS,
                submitted_by=staff_2,
                assigned_to=admin_user,
                admin_remarks='Plumber scheduled to inspect tomorrow morning.',
            )
            MaintenanceRequest.objects.create(
                title='Broken Chair Repair',
                description='Three student desks in Room 305 have loose hinges.',
                location='Academic Block B - Room 305',
                category=MaintenanceRequest.CATEGORY_FURNITURE,
                priority=MaintenanceRequest.PRIORITY_LOW,
                status=MaintenanceRequest.STATUS_RESOLVED,
                submitted_by=staff_1,
                assigned_to=admin_user,
                admin_remarks='Carpentry team replaced hinges and tested all desks.',
            )

        # 9. Fee Records
        if not FeeRecord.objects.exists():
            FeeRecord.objects.create(
                student=students[0],
                title='Semester 4 Tuition Fee',
                fee_type=FeeRecord.TYPE_TUITION,
                academic_year='2026-2027',
                amount=Decimal('45000.00'),
                paid_amount=Decimal('45000.00'),
                due_date=today - timedelta(days=5),
                paid_date=today - timedelta(days=10),
                status=FeeRecord.STATUS_PAID,
                transaction_ref='TXN202600112',
                created_by=staff_1,
            )
            FeeRecord.objects.create(
                student=students[1],
                title='Semester 4 Tuition Fee',
                fee_type=FeeRecord.TYPE_TUITION,
                academic_year='2026-2027',
                amount=Decimal('45000.00'),
                paid_amount=Decimal('25000.00'),
                due_date=today + timedelta(days=15),
                status=FeeRecord.STATUS_PARTIAL,
                transaction_ref='TXN202600145',
                remarks='Second installment promised before finals.',
                created_by=staff_1,
            )
            FeeRecord.objects.create(
                student=students[2],
                title='Semester 4 Exam Fee',
                fee_type=FeeRecord.TYPE_EXAM,
                academic_year='2026-2027',
                amount=Decimal('3500.00'),
                paid_amount=Decimal('0.00'),
                due_date=today + timedelta(days=7),
                status=FeeRecord.STATUS_PENDING,
                created_by=staff_1,
            )
            FeeRecord.objects.create(
                student=students[3],
                title='Library Caution Deposit',
                fee_type=FeeRecord.TYPE_LIBRARY,
                academic_year='2026-2027',
                amount=Decimal('1500.00'),
                paid_amount=Decimal('0.00'),
                due_date=today - timedelta(days=12),
                status=FeeRecord.STATUS_OVERDUE,
                created_by=staff_2,
            )

        # 10. Events & Event Registrations
        ev1, _ = Event.objects.get_or_create(
            title='Annual Tech Fest 2026',
            defaults={
                'description': 'Flagship college technical festival featuring hackathons, robotics showcases, coding sprints, and industry keynotes.',
                'event_date': today + timedelta(days=18),
                'event_time': time(9, 30),
                'venue': 'Main Auditorium & Innovation Hub',
                'organizer': 'Department of Computer Science',
                'max_participants': 200,
                'is_published': True,
                'created_by': staff_1,
            },
        )
        ev2, _ = Event.objects.get_or_create(
            title='Cultural Night & Music Fiesta',
            defaults={
                'description': 'Evening of live performances, drama, dance, and student art exhibitions celebrating campus diversity.',
                'event_date': today + timedelta(days=35),
                'event_time': time(17, 30),
                'venue': 'Open Air Amphitheatre',
                'organizer': 'Student Affairs Committee',
                'max_participants': 350,
                'is_published': True,
                'created_by': staff_2,
            },
        )

        # Sample event registrations (submitted via Flutter in Stage 2)
        EventRegistration.objects.get_or_create(
            event=ev1, student=students[0],
            defaults={'status': EventRegistration.STATUS_APPROVED, 'reviewed_by': staff_1, 'reviewed_at': timezone.now()},
        )
        EventRegistration.objects.get_or_create(
            event=ev1, student=students[1],
            defaults={'status': EventRegistration.STATUS_PENDING},
        )
        EventRegistration.objects.get_or_create(
            event=ev1, student=students[2],
            defaults={'status': EventRegistration.STATUS_PENDING},
        )
        EventRegistration.objects.get_or_create(
            event=ev1, student=students[3],
            defaults={'status': EventRegistration.STATUS_REJECTED, 'reviewed_by': staff_1, 'reviewed_at': timezone.now(), 'remarks': 'Prerequisite workshop not completed.'},
        )
        EventRegistration.objects.get_or_create(
            event=ev2, student=students[0],
            defaults={'status': EventRegistration.STATUS_PENDING},
        )

        # 11. Books & Book Reviews
        b1, _ = Book.objects.get_or_create(
            isbn='978-0132350884',
            defaults={
                'title': 'Clean Code',
                'author': 'Robert C. Martin',
                'category': 'Computer Science',
                'publisher': 'Prentice Hall',
                'total_copies': 8,
                'available_copies': 5,
                'is_available': True,
                'shelf_location': 'Rack CS-02',
                'description': 'A handbook of agile software craftsmanship covering readable, maintainable code practices.',
                'added_by': staff_2,
            },
        )
        b2, _ = Book.objects.get_or_create(
            isbn='978-0262033848',
            defaults={
                'title': 'Introduction to Algorithms',
                'author': 'Thomas H. Cormen',
                'category': 'Computer Science',
                'publisher': 'MIT Press',
                'total_copies': 6,
                'available_copies': 4,
                'is_available': True,
                'shelf_location': 'Rack CS-05',
                'description': 'Comprehensive reference covering data structures, graph algorithms, and complexity analysis.',
                'added_by': staff_2,
            },
        )
        b3, _ = Book.objects.get_or_create(
            isbn='978-0134092669',
            defaults={
                'title': 'Computer Networking: A Top-Down Approach',
                'author': 'James F. Kurose',
                'category': 'Electronics & Networks',
                'publisher': 'Pearson',
                'total_copies': 4,
                'available_copies': 0,
                'is_available': False,
                'shelf_location': 'Rack EC-01',
                'description': 'Classic textbook introducing networking concepts from the application layer downward.',
                'added_by': staff_2,
            },
        )

        BookReview.objects.get_or_create(
            book=b1, student=students[0],
            defaults={'rating': 5, 'comment': 'Essential reading for software engineering labs! Very clear refactoring examples.'},
        )
        BookReview.objects.get_or_create(
            book=b1, student=students[1],
            defaults={'rating': 4, 'comment': 'Great practical advice, though a few chapters are Java-heavy.'},
        )
        BookReview.objects.get_or_create(
            book=b2, student=students[2],
            defaults={'rating': 5, 'comment': 'Best reference for algorithm design and semester exam prep.'},
        )

        # 12. Initial Activity Log entries
        if not ActivityLog.objects.exists():
            ActivityLog.objects.create(
                user=admin_user,
                action='System Seeded',
                module='System',
                description='Initial sample users for all 6 roles and Stage 1 demo data populated.',
            )
            ActivityLog.objects.create(
                user=principal_user,
                action='PTA Meeting Scheduled',
                module='PTA',
                description='Scheduled Semester 4 Progress & Placement Briefing.',
            )
            ActivityLog.objects.create(
                user=staff_1,
                action='Event Published',
                module='Events',
                description='Published Annual Tech Fest 2026.',
            )

        self.stdout.write(self.style.SUCCESS('Sample data seeded successfully!'))
        self.stdout.write('')
        self.stdout.write('Stage 1 Web Portal Credentials (can log in at /login/):')
        self.stdout.write('  Admin     : admin     / Admin@123')
        self.stdout.write('  Principal : principal / Principal@123')
        self.stdout.write('  Staff     : staff1    / Staff@123   (also staff2 / Staff@123)')
        self.stdout.write('')
        self.stdout.write('Stage 2 Mobile-Only Credentials (blocked on web with "Please use the mobile app."):')
        self.stdout.write('  Student   : student1  / Student@123 (student5 is inactive)')
        self.stdout.write('  Teacher   : teacher1  / Teacher@123')
        self.stdout.write('  Parent    : parent1   / Parent@123')
