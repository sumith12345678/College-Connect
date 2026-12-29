"""Tests for College Connect Stage 2 Mobile REST APIs (DRF Token Authentication)."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from college_admin.models import Book, Event, Notification, StudentProfile, User
from college_users.models import Attendance, Exam, Mark, StudentSkill, Subject


class Stage2MobileAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')
        call_command('seed_stage2')
        cls.admin = User.objects.get(username='admin')
        cls.staff = User.objects.get(username='staff1')
        cls.principal = User.objects.get(username='principal')
        cls.student = User.objects.get(username='student1')
        cls.inactive_student = User.objects.get(username='student5')
        cls.student2 = User.objects.get(username='student2')
        cls.teacher = User.objects.get(username='teacher1')
        cls.teacher2 = User.objects.get(username='teacher2')
        cls.parent = User.objects.get(username='parent1')  # linked to student1 & student4

    def _auth_client(self, user):
        client = APIClient()
        token, _ = Token.objects.get_or_create(user=user)
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client

    def test_api_docs_accessible(self):
        res = APIClient().get(reverse('api_docs'))
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])
        self.assertEqual(res.data['data']['authentication']['type'], 'DRF Token Authentication')

    def test_login_returns_drf_token_for_mobile_roles(self):
        client = APIClient()
        res = client.post(
            reverse('api_login'),
            {'username': 'student1', 'password': 'Student@123'},
            format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data['success'])
        self.assertEqual(res.data['data']['token_type'], 'Token')
        self.assertTrue(Token.objects.filter(user=self.student, key=res.data['data']['token']).exists())

    def test_login_blocks_web_roles_and_inactive_users(self):
        client = APIClient()
        for uname, pwd in [
            ('admin', 'Admin@123'),
            ('staff1', 'Staff@123'),
            ('principal', 'Principal@123'),
        ]:
            res = client.post(reverse('api_login'), {'username': uname, 'password': pwd}, format='json')
            self.assertEqual(res.status_code, 403)
            self.assertFalse(res.data['success'])
            self.assertEqual(res.data['message'], 'Please use the web portal.')

        res = client.post(reverse('api_login'), {'username': 'student5', 'password': 'Student@123'}, format='json')
        self.assertEqual(res.status_code, 403)
        self.assertFalse(res.data['success'])

    def test_token_refresh_me_logout_and_change_password(self):
        client = self._auth_client(self.student)

        me = client.get(reverse('api_me'))
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data['data']['username'], 'student1')

        old_token = Token.objects.get(user=self.student).key
        ref = client.post(reverse('api_token_refresh'))
        self.assertEqual(ref.status_code, 200)
        new_token = ref.data['data']['token']
        self.assertNotEqual(old_token, new_token)

        client.credentials(HTTP_AUTHORIZATION=f'Token {new_token}')
        out = client.post(reverse('api_logout'))
        self.assertEqual(out.status_code, 200)
        self.assertFalse(Token.objects.filter(user=self.student).exists())

        # Token no longer works after logout
        self.assertEqual(client.get(reverse('api_me')).status_code, 401)

    def test_role_permissions_enforce_403(self):
        student_c = self._auth_client(self.student)
        teacher_c = self._auth_client(self.teacher)
        parent_c = self._auth_client(self.parent)
        admin_c = self._auth_client(self.admin)

        self.assertEqual(student_c.get(reverse('api_teacher_students')).status_code, 403)
        self.assertEqual(student_c.get(reverse('api_parent_children')).status_code, 403)
        self.assertEqual(teacher_c.get(reverse('api_student_profile')).status_code, 403)
        self.assertEqual(teacher_c.get(reverse('api_parent_children')).status_code, 403)
        self.assertEqual(parent_c.get(reverse('api_student_profile')).status_code, 403)
        self.assertEqual(parent_c.get(reverse('api_teacher_students')).status_code, 403)
        self.assertEqual(admin_c.get(reverse('api_notifications')).status_code, 403)

    def test_shared_notifications_and_books_endpoints(self):
        student_c = self._auth_client(self.student)
        teacher_c = self._auth_client(self.teacher)
        parent_c = self._auth_client(self.parent)

        # Notifications list & mark read
        notes = student_c.get(reverse('api_notifications'))
        self.assertEqual(notes.status_code, 200)
        note_id = notes.data['data']['results'][0]['id']
        mark_read = student_c.post(reverse('api_notification_read', args=[note_id]))
        self.assertEqual(mark_read.status_code, 200)
        self.assertTrue(mark_read.data['data']['is_read'])

        # Books list & detail
        books = student_c.get(reverse('api_books') + '?q=Clean')
        self.assertEqual(books.status_code, 200)
        book = Book.objects.exclude(isbn='978-0132350884').first()
        self.assertEqual(student_c.get(reverse('api_book_detail', args=[book.pk])).status_code, 200)

        # Student & Teacher can review; Parent gets 403
        rev_url = reverse('api_book_review_create', args=[book.pk])
        self.assertEqual(
            parent_c.post(rev_url, {'rating': 5, 'comment': 'Nice book'}, format='json').status_code,
            403,
        )
        self.assertEqual(
            teacher_c.post(rev_url, {'rating': 5, 'comment': 'Recommended for lab.'}, format='json').status_code,
            201,
        )
        self.assertEqual(
            student_c.post(rev_url, {'rating': 4, 'comment': 'Helpful textbook.'}, format='json').status_code,
            201,
        )

    def test_student_endpoints_and_duplicate_event_block(self):
        c = self._auth_client(self.student)

        # Profile GET & PATCH phone
        self.assertEqual(c.get(reverse('api_student_profile')).status_code, 200)
        patch = c.patch(reverse('api_student_profile'), {'phone': '9999988888'}, format='json')
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(patch.data['data']['phone'], '9999988888')

        # Skills CRUD
        create_res = c.post(
            reverse('api_student_skills'),
            {'skill_name': 'Dart', 'level': 'intermediate', 'description': 'State management'},
            format='json',
        )
        self.assertEqual(create_res.status_code, 201)
        skill_id = create_res.data['data']['id']
        self.assertEqual(
            c.put(
                reverse('api_student_skill_detail', args=[skill_id]),
                {'skill_name': 'Dart', 'level': 'advanced', 'description': 'Updated'},
                format='json',
            ).status_code,
            200,
        )
        self.assertEqual(c.delete(reverse('api_student_skill_detail', args=[skill_id])).status_code, 200)

        # Duplicate event application blocked
        ev = Event.objects.create(
            title='API Test Hackathon',
            description='24-hour coding event.',
            event_date=date.today() + timedelta(days=15),
            is_published=True,
        )
        self.assertEqual(c.get(reverse('api_student_events')).status_code, 200)
        self.assertEqual(c.get(reverse('api_student_event_detail', args=[ev.pk])).status_code, 200)
        self.assertEqual(c.post(reverse('api_student_event_apply', args=[ev.pk])).status_code, 201)
        self.assertEqual(c.post(reverse('api_student_event_apply', args=[ev.pk])).status_code, 400)
        self.assertEqual(c.get(reverse('api_student_my_events')).status_code, 200)
        self.assertEqual(c.get(reverse('api_student_messages')).status_code, 200)

    def test_monthly_attendance_percentage_calculation(self):
        sp = StudentProfile.objects.get(user=self.student)
        Attendance.objects.filter(student=sp).delete()
        target_year, target_month = 2026, 1
        # 2 present, 1 late, 1 absent = 2 / 4 * 100 = 50.0%
        Attendance.objects.create(student=sp, date=date(target_year, target_month, 1), status='present', marked_by=self.teacher)
        Attendance.objects.create(student=sp, date=date(target_year, target_month, 2), status='present', marked_by=self.teacher)
        Attendance.objects.create(student=sp, date=date(target_year, target_month, 3), status='late', marked_by=self.teacher)
        Attendance.objects.create(student=sp, date=date(target_year, target_month, 4), status='absent', marked_by=self.teacher)

        c = self._auth_client(self.student)
        res = c.get(reverse('api_student_attendance_summary') + '?month=2026-01')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['data']['total_days'], 4)
        self.assertEqual(res.data['data']['present_days'], 2)
        self.assertEqual(res.data['data']['attendance_percentage'], 50.0)

        # Parent sees exact same percentage for linked child
        parent_c = self._auth_client(self.parent)
        pres = parent_c.get(reverse('api_parent_child_attendance_summary', args=[sp.pk]) + '?month=2026-01')
        self.assertEqual(pres.status_code, 200)
        self.assertEqual(pres.data['data']['attendance_percentage'], 50.0)

    def test_teacher_bulk_attendance_ownership_marks_and_messages(self):
        t1_c = self._auth_client(self.teacher)
        t2_c = self._auth_client(self.teacher2)
        s1 = StudentProfile.objects.get(user=self.student)
        s2 = StudentProfile.objects.get(user=self.student2)
        sub = Subject.objects.first()
        exam = Exam.objects.first()

        # Bulk mark attendance
        att_date = '2026-02-10'
        res = t1_c.post(
            reverse('api_teacher_attendance'),
            {
                'date': att_date,
                'records': [
                    {'student_id': s1.pk, 'status': 'present'},
                    {'student_id': s2.pk, 'status': 'absent'},
                ],
            },
            format='json',
        )
        self.assertEqual(res.status_code, 201)
        rec_id = res.data['data'][0]['id']

        # Another teacher cannot edit teacher1's attendance record
        self.assertEqual(
            t2_c.patch(reverse('api_teacher_attendance_update', args=[rec_id]), {'status': 'late'}, format='json').status_code,
            403,
        )
        # Owner can update
        self.assertEqual(
            t1_c.patch(reverse('api_teacher_attendance_update', args=[rec_id]), {'status': 'late'}, format='json').status_code,
            200,
        )

        # Marks create + ownership enforcement
        new_exam = Exam.objects.create(name='Unit Test 9', date=date(2026, 3, 1), maximum_marks=25)
        mark_res = t1_c.post(
            reverse('api_teacher_marks'),
            {'student': s1.pk, 'subject': sub.pk, 'exam': new_exam.pk, 'marks_obtained': '22.50'},
            format='json',
        )
        self.assertEqual(mark_res.status_code, 201)
        mark_id = mark_res.data['data']['id']
        self.assertEqual(
            t2_c.put(reverse('api_teacher_marks_update', args=[mark_id]), {'marks_obtained': '20.00'}, format='json').status_code,
            403,
        )
        self.assertEqual(
            t1_c.put(reverse('api_teacher_marks_update', args=[mark_id]), {'marks_obtained': '24.00'}, format='json').status_code,
            200,
        )

        # Performance + messages
        self.assertEqual(t1_c.get(reverse('api_teacher_student_performance', args=[s1.pk])).status_code, 200)
        msg_res = t1_c.post(
            reverse('api_teacher_messages'),
            {'student_ids': [s1.pk], 'subject': 'Test Alert', 'body': 'Please bring lab manual.'},
            format='json',
        )
        self.assertEqual(msg_res.status_code, 201)
        self.assertEqual(t1_c.get(reverse('api_teacher_messages')).status_code, 200)

    def test_parent_only_sees_linked_children(self):
        parent_c = self._auth_client(self.parent)
        s1 = StudentProfile.objects.get(user=self.student)   # linked to parent1
        s2 = StudentProfile.objects.get(user=self.student2)  # NOT linked to parent1

        self.assertEqual(parent_c.get(reverse('api_parent_children')).status_code, 200)
        self.assertEqual(parent_c.get(reverse('api_parent_child_detail', args=[s1.pk])).status_code, 200)
        self.assertEqual(parent_c.get(reverse('api_parent_child_detail', args=[s2.pk])).status_code, 404)
        self.assertEqual(parent_c.get(reverse('api_parent_child_marks', args=[s1.pk])).status_code, 200)
        self.assertEqual(parent_c.get(reverse('api_parent_child_attendance', args=[s1.pk])).status_code, 200)
        self.assertEqual(parent_c.get(reverse('api_parent_pta_meetings')).status_code, 200)
        self.assertEqual(parent_c.get(reverse('api_parent_announcements')).status_code, 200)
