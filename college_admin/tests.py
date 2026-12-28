"""Smoke and integration tests for College Connect Stage 1 (no forms.py)."""

import json
import os
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from .models import (
    Book,
    Event,
    EventRegistration,
    FeeRecord,
    MaintenanceRequest,
    Message,
    Notification,
    PTAMeeting,
    StudentProfile,
    User,
)


class CollegeConnectStage1Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')
        cls.admin = User.objects.get(username='admin')
        cls.principal = User.objects.get(username='principal')
        cls.staff = User.objects.get(username='staff1')
        cls.student = User.objects.get(username='student1')
        cls.inactive_student = User.objects.get(username='student5')
        cls.teacher = User.objects.get(username='teacher1')
        cls.parent = User.objects.get(username='parent1')

    def test_mobile_roles_blocked_on_web_login(self):
        client = Client()
        for uname, pwd in [
            ('student1', 'Student@123'),
            ('teacher1', 'Teacher@123'),
            ('parent1', 'Parent@123'),
        ]:
            res = client.post(reverse('login'), {'username': uname, 'password': pwd})
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, 'Please use the mobile app.')

    def test_inactive_user_blocked_on_web_login(self):
        client = Client()
        res = client.post(reverse('login'), {'username': 'student5', 'password': 'Student@123'})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'inactive')

    def test_role_based_login_redirects_and_403(self):
        client = Client()

        # Admin redirect + wrong role 403
        self.assertTrue(client.login(username='admin', password='Admin@123'))
        self.assertRedirects(client.get(reverse('home')), reverse('admin_dashboard'))
        self.assertEqual(client.get(reverse('principal_dashboard')).status_code, 403)
        self.assertEqual(client.get(reverse('staff_dashboard')).status_code, 403)

        # Principal redirect + wrong role 403
        client.logout()
        self.assertTrue(client.login(username='principal', password='Principal@123'))
        self.assertRedirects(client.get(reverse('home')), reverse('principal_dashboard'))
        self.assertEqual(client.get(reverse('admin_dashboard')).status_code, 403)
        self.assertEqual(client.get(reverse('staff_dashboard')).status_code, 403)

        # Staff redirect + wrong role 403
        client.logout()
        self.assertTrue(client.login(username='staff1', password='Staff@123'))
        self.assertRedirects(client.get(reverse('home')), reverse('staff_dashboard'))
        self.assertEqual(client.get(reverse('admin_dashboard')).status_code, 403)
        self.assertEqual(client.get(reverse('principal_dashboard')).status_code, 403)

    def test_all_admin_pages_render(self):
        client = Client()
        client.force_login(self.admin)
        req_obj = MaintenanceRequest.objects.first()

        urls = [
            reverse('profile'),
            reverse('change_password'),
            reverse('admin_dashboard'),
            reverse('admin_user_list'),
            reverse('admin_user_create'),
            reverse('admin_user_detail', args=[self.parent.pk]),
            reverse('admin_user_edit', args=[self.student.pk]),
            reverse('admin_role_permissions'),
            reverse('admin_activity_log'),
            reverse('admin_maintenance_list'),
            reverse('admin_maintenance_detail', args=[req_obj.pk]),
        ]
        for url in urls:
            res = client.get(url)
            self.assertEqual(res.status_code, 200, f'Failed URL: {url}')

    def test_all_principal_pages_render(self):
        client = Client()
        client.force_login(self.principal)
        pta = PTAMeeting.objects.first()

        urls = [
            reverse('principal_dashboard'),
            reverse('principal_teacher_list'),
            reverse('principal_staff_list'),
            reverse('principal_parent_list'),
            reverse('principal_student_list'),
            reverse('principal_notification_list'),
            reverse('principal_notification_create'),
            reverse('principal_pta_list'),
            reverse('principal_pta_create'),
            reverse('principal_pta_edit', args=[pta.pk]),
            reverse('principal_event_list'),
            reverse('principal_maintenance_list'),
        ]
        for url in urls:
            res = client.get(url)
            self.assertEqual(res.status_code, 200, f'Failed URL: {url}')

    def test_all_staff_pages_render(self):
        client = Client()
        client.force_login(self.staff)
        req_obj = MaintenanceRequest.objects.filter(submitted_by=self.staff).first()
        fee = FeeRecord.objects.first()
        ev = Event.objects.first()
        book = Book.objects.first()

        urls = [
            reverse('staff_dashboard'),
            reverse('staff_message_list'),
            reverse('staff_message_compose'),
            reverse('staff_maintenance_list'),
            reverse('staff_maintenance_create'),
            reverse('staff_maintenance_detail', args=[req_obj.pk]),
            reverse('staff_fee_list'),
            reverse('staff_fee_create'),
            reverse('staff_fee_detail', args=[fee.pk]),
            reverse('staff_fee_edit', args=[fee.pk]),
            reverse('staff_event_list'),
            reverse('staff_event_create'),
            reverse('staff_event_detail', args=[ev.pk]),
            reverse('staff_event_edit', args=[ev.pk]),
            reverse('staff_event_registrations', args=[ev.pk]),
            reverse('staff_book_list'),
            reverse('staff_book_create'),
            reverse('staff_book_detail', args=[book.pk]),
            reverse('staff_book_edit', args=[book.pk]),
        ]
        for url in urls:
            res = client.get(url)
            self.assertEqual(res.status_code, 200, f'Failed URL: {url}')

    def test_ajax_endpoints(self):
        # 1. Admin toggle active user + maintenance status update
        admin_client = Client()
        admin_client.force_login(self.admin)

        res = admin_client.post(
            reverse('admin_user_toggle_active', args=[self.student.pk]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()['is_active'])

        req_obj = MaintenanceRequest.objects.first()
        res = admin_client.post(
            reverse('admin_maintenance_status_ajax', args=[req_obj.pk]),
            data=json.dumps({'status': 'resolved', 'admin_remarks': 'Fixed in test'}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['status'], 'resolved')

        # 2. Staff approve event registration
        staff_client = Client()
        staff_client.force_login(self.staff)
        reg = EventRegistration.objects.filter(status=EventRegistration.STATUS_PENDING).first()
        res = staff_client.post(
            reverse('staff_registration_status_ajax', args=[reg.event_id, reg.pk]),
            data=json.dumps({'status': 'approved'}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['status'], 'approved')

        # 3. AJAX list search returns 200 and filtered HTML
        res = admin_client.get(
            reverse('admin_user_list') + '?q=principal',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Dr. Meera Nair')

    def test_direct_validation_without_forms_py(self):
        client = Client()
        client.force_login(self.staff)

        # Missing required fields in book create
        res = client.post(reverse('staff_book_create'), {'title': '', 'author': '', 'total_copies': '0', 'available_copies': '5'})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Book title is required.')
        self.assertContains(res, 'Author name is required.')
        self.assertContains(res, 'Total copies must be at least 1.')

        # Valid event creation
        res = client.post(reverse('staff_event_create'), {
            'title': 'Science Symposium',
            'description': 'Annual science showcase for all students.',
            'event_date': (date.today() + timedelta(days=30)).isoformat(),
            'event_time': '11:00',
            'venue': 'Main Hall',
            'organizer': 'Physics Dept',
            'is_published': 'on',
        })
        self.assertEqual(res.status_code, 302)
        self.assertTrue(Event.objects.filter(title='Science Symposium').exists())

    def test_no_forms_py_exists(self):
        forms_path = os.path.join(settings.BASE_DIR, 'college_admin', 'forms.py')
        self.assertFalse(os.path.exists(forms_path))

    def test_notification_unpublished_checkbox_respected(self):
        client = Client()
        client.force_login(self.principal)
        res = client.post(reverse('principal_notification_create'), {
            'title': 'Draft Campus Notice',
            'message': 'This notice should remain saved as a draft.',
            'notification_type': Notification.TYPE_ANNOUNCEMENT,
            'audience': Notification.AUDIENCE_ALL,
            # is_published intentionally omitted (unchecked)
        })
        self.assertEqual(res.status_code, 302)
        note = Notification.objects.get(title='Draft Campus Notice')
        self.assertFalse(note.is_published)

    def test_maintenance_ajax_returns_updated_counts(self):
        client = Client()
        client.force_login(self.admin)
        req_obj = MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_PENDING).first()
        res = client.post(
            reverse('admin_maintenance_status_ajax', args=[req_obj.pk]),
            data=json.dumps({'status': 'in_progress', 'admin_remarks': 'Assigned technician'}),
            content_type='application/json',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])
        self.assertIn('counts', data)
        self.assertEqual(
            data['counts']['in_progress'],
            MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_IN_PROGRESS).count(),
        )

    def test_staff_email_uses_bcc_for_privacy(self):
        client = Client()
        client.force_login(self.staff)
        res = client.post(reverse('staff_message_compose'), {
            'recipient_group': Message.GROUP_STUDENTS,
            'subject': 'Privacy Safe Announcement',
            'body': 'Hello students, this message uses BCC.',
        })
        self.assertEqual(res.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertGreater(len(sent_email.bcc), 0)
        self.assertNotIn('aarav.patel@collegeconnect.edu', sent_email.to)
        self.assertIn('aarav.patel@collegeconnect.edu', sent_email.bcc)
        self.assertTrue(Message.objects.filter(subject='Privacy Safe Announcement', sent_status=Message.STATUS_SENT).exists())

    def test_fee_validation_and_status_sync(self):
        client = Client()
        client.force_login(self.staff)
        student = StudentProfile.objects.first()

        # Paid amount > amount rejected
        res = client.post(reverse('staff_fee_create'), {
            'student': str(student.pk),
            'title': 'Overpaid Test Fee',
            'fee_type': FeeRecord.TYPE_TUITION,
            'academic_year': '2026-2027',
            'amount': '1000.00',
            'paid_amount': '1500.00',
            'due_date': (date.today() + timedelta(days=10)).isoformat(),
        })
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Paid amount cannot exceed the total fee amount.')

        # Valid full payment auto-syncs to PAID
        res = client.post(reverse('staff_fee_create'), {
            'student': str(student.pk),
            'title': 'Lab Fee Paid Test',
            'fee_type': FeeRecord.TYPE_OTHER,
            'academic_year': '2026-2027',
            'amount': '500.00',
            'paid_amount': '500.00',
            'due_date': (date.today() + timedelta(days=10)).isoformat(),
        })
        self.assertEqual(res.status_code, 302)
        fee = FeeRecord.objects.get(title='Lab Fee Paid Test')
        self.assertEqual(fee.status, FeeRecord.STATUS_PAID)
        self.assertEqual(fee.balance_amount, Decimal('0.00'))

    def test_custom_404_page(self):
        client = Client()
        client.force_login(self.admin)
        res = client.get('/this-route-does-not-exist/')
        self.assertEqual(res.status_code, 404)
        self.assertContains(res, 'Page Not Found', status_code=404)
