"""
Models for College Connect - Stage 1 (college_admin app).

Defines the custom User model (AUTH_USER_MODEL) and all 13 domain models:
StudentProfile, TeacherProfile, StaffProfile, Notification, PTAMeeting,
Message, MaintenanceRequest, FeeRecord, Event, EventRegistration, Book,
BookReview, and ActivityLog.
"""

from decimal import Decimal
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.utils import timezone


class User(AbstractUser):
    """Custom user model with role-based access control for 6 college roles."""

    ROLE_ADMIN = 1
    ROLE_STAFF = 2
    ROLE_PRINCIPAL = 3
    ROLE_STUDENT = 4
    ROLE_TEACHER = 5
    ROLE_PARENT = 6

    ROLE_CHOICES = (
        (ROLE_ADMIN, 'Admin'),
        (ROLE_STAFF, 'Staff'),
        (ROLE_PRINCIPAL, 'Principal'),
        (ROLE_STUDENT, 'Student'),
        (ROLE_TEACHER, 'Teacher'),
        (ROLE_PARENT, 'Parent'),
    )

    WEB_ROLES = (ROLE_ADMIN, ROLE_STAFF, ROLE_PRINCIPAL)
    MOBILE_ROLES = (ROLE_STUDENT, ROLE_TEACHER, ROLE_PARENT)

    ROLE_GROUP_NAMES = {
        ROLE_ADMIN: 'Role: Admin',
        ROLE_STAFF: 'Role: Staff',
        ROLE_PRINCIPAL: 'Role: Principal',
        ROLE_STUDENT: 'Role: Student',
        ROLE_TEACHER: 'Role: Teacher',
        ROLE_PARENT: 'Role: Parent',
    }

    role = models.PositiveSmallIntegerField(choices=ROLE_CHOICES, default=ROLE_ADMIN, db_index=True)
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    profile_picture = models.ImageField(upload_to='profiles/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['first_name', 'last_name', 'username']
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        full_name = self.get_full_name().strip()
        label = full_name if full_name else self.username
        return f'{label} ({self.get_role_display()})'

    @property
    def display_name(self):
        return self.get_full_name().strip() or self.username

    @property
    def is_web_role(self):
        return self.role in self.WEB_ROLES

    @property
    def is_mobile_role(self):
        return self.role in self.MOBILE_ROLES

    @property
    def role_badge_class(self):
        mapping = {
            self.ROLE_ADMIN: 'bg-danger-subtle text-danger border border-danger-subtle',
            self.ROLE_STAFF: 'bg-primary-subtle text-primary border border-primary-subtle',
            self.ROLE_PRINCIPAL: 'bg-warning-subtle text-dark border border-warning-subtle',
            self.ROLE_STUDENT: 'bg-success-subtle text-success border border-success-subtle',
            self.ROLE_TEACHER: 'bg-info-subtle text-info-emphasis border border-info-subtle',
            self.ROLE_PARENT: 'bg-secondary-subtle text-secondary border border-secondary-subtle',
        }
        return mapping.get(self.role, 'bg-light text-dark')

    @property
    def dashboard_url_name(self):
        mapping = {
            self.ROLE_ADMIN: 'admin_dashboard',
            self.ROLE_STAFF: 'staff_dashboard',
            self.ROLE_PRINCIPAL: 'principal_dashboard',
        }
        return mapping.get(self.role, 'login')


class StudentProfile(models.Model):
    """Extended profile for students, including links to one or more parent users."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
        limit_choices_to={'role': User.ROLE_STUDENT},
    )
    roll_number = models.CharField(max_length=30, unique=True)
    department = models.CharField(max_length=100)
    semester = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    batch = models.CharField(max_length=20, blank=True, help_text='e.g. 2024-2028')
    date_of_birth = models.DateField(blank=True, null=True)
    parents = models.ManyToManyField(
        User,
        blank=True,
        related_name='children_profiles',
        limit_choices_to={'role': User.ROLE_PARENT},
    )
    guardian_phone = models.CharField(max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['roll_number']
        verbose_name = 'Student Profile'
        verbose_name_plural = 'Student Profiles'

    def __str__(self):
        return f'{self.roll_number} - {self.user.display_name}'


class TeacherProfile(models.Model):
    """Extended profile for faculty/teachers."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='teacher_profile',
        limit_choices_to={'role': User.ROLE_TEACHER},
    )
    employee_id = models.CharField(max_length=30, unique=True)
    department = models.CharField(max_length=100)
    designation = models.CharField(max_length=100, default='Assistant Professor')
    qualification = models.CharField(max_length=150, blank=True)
    joining_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['employee_id']
        verbose_name = 'Teacher Profile'
        verbose_name_plural = 'Teacher Profiles'

    def __str__(self):
        return f'{self.employee_id} - {self.user.display_name}'


class StaffProfile(models.Model):
    """Extended profile for administrative/college staff."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='staff_profile',
        limit_choices_to={'role': User.ROLE_STAFF},
    )
    employee_id = models.CharField(max_length=30, unique=True)
    department = models.CharField(max_length=100, default='Administration')
    designation = models.CharField(max_length=100, default='Office Staff')
    joining_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['employee_id']
        verbose_name = 'Staff Profile'
        verbose_name_plural = 'Staff Profiles'

    def __str__(self):
        return f'{self.employee_id} - {self.user.display_name}'


class Notification(models.Model):
    """Notifications, announcements, urgent alerts, and PTA parent alerts sent by Principal."""

    TYPE_TEACHER = 'teacher'
    TYPE_ANNOUNCEMENT = 'announcement'
    TYPE_URGENT = 'urgent'
    TYPE_PTA = 'pta'

    TYPE_CHOICES = (
        (TYPE_TEACHER, 'Teacher Notification'),
        (TYPE_ANNOUNCEMENT, 'Announcement (All Members)'),
        (TYPE_URGENT, 'Urgent Notification'),
        (TYPE_PTA, 'PTA Meeting Alert'),
    )

    AUDIENCE_ALL = 'all'
    AUDIENCE_TEACHERS = 'teachers'
    AUDIENCE_STAFF = 'staff'
    AUDIENCE_STUDENTS = 'students'
    AUDIENCE_PARENTS = 'parents'

    AUDIENCE_CHOICES = (
        (AUDIENCE_ALL, 'All Members'),
        (AUDIENCE_TEACHERS, 'Teachers'),
        (AUDIENCE_STAFF, 'Staff'),
        (AUDIENCE_STUDENTS, 'Students'),
        (AUDIENCE_PARENTS, 'Parents'),
    )

    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_ANNOUNCEMENT)
    audience = models.CharField(max_length=20, choices=AUDIENCE_CHOICES, default=AUDIENCE_ALL)
    sender = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='sent_notifications',
    )
    is_urgent = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Notification'
        verbose_name_plural = 'Notifications'

    def __str__(self):
        return f'[{self.get_notification_type_display()}] {self.title}'

    @property
    def type_badge_class(self):
        mapping = {
            self.TYPE_TEACHER: 'bg-info-subtle text-info-emphasis',
            self.TYPE_ANNOUNCEMENT: 'bg-primary-subtle text-primary',
            self.TYPE_URGENT: 'bg-danger text-white',
            self.TYPE_PTA: 'bg-warning-subtle text-dark',
        }
        return mapping.get(self.notification_type, 'bg-secondary-subtle text-secondary')


class PTAMeeting(models.Model):
    """Parent-Teacher Association meetings scheduled and published by Principal."""

    title = models.CharField(max_length=200)
    description = models.TextField()
    meeting_date = models.DateField()
    meeting_time = models.TimeField()
    venue = models.CharField(max_length=200)
    target_department = models.CharField(max_length=100, blank=True, default='All Departments')
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_pta_meetings',
    )
    is_published = models.BooleanField(default=False)
    parents_notified = models.BooleanField(default=False)
    notified_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['meeting_date', 'meeting_time']
        verbose_name = 'PTA Meeting'
        verbose_name_plural = 'PTA Meetings'

    def __str__(self):
        return f'{self.title} ({self.meeting_date})'

    @property
    def is_upcoming(self):
        return self.meeting_date >= timezone.localdate()


class Message(models.Model):
    """Email messages and announcements sent by Staff via Gmail SMTP."""

    GROUP_STUDENTS = 'students'
    GROUP_TEACHERS = 'teachers'
    GROUP_BOTH = 'both'
    GROUP_CUSTOM = 'custom'

    GROUP_CHOICES = (
        (GROUP_STUDENTS, 'All Active Students'),
        (GROUP_TEACHERS, 'All Active Teachers'),
        (GROUP_BOTH, 'Students & Teachers'),
        (GROUP_CUSTOM, 'Selected Recipients'),
    )

    STATUS_SENT = 'sent'
    STATUS_PARTIAL = 'partial'
    STATUS_FAILED = 'failed'

    STATUS_CHOICES = (
        (STATUS_SENT, 'Sent'),
        (STATUS_PARTIAL, 'Partially Sent'),
        (STATUS_FAILED, 'Failed'),
    )

    sender = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='sent_messages',
    )
    subject = models.CharField(max_length=255)
    body = models.TextField()
    recipient_group = models.CharField(max_length=20, choices=GROUP_CHOICES, default=GROUP_STUDENTS)
    recipients = models.ManyToManyField(User, blank=True, related_name='received_messages')
    recipient_emails = models.TextField(blank=True, help_text='Comma-separated snapshot of target emails')
    recipient_count = models.PositiveIntegerField(default=0)
    sent_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_SENT)
    error_message = models.TextField(blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-sent_at']
        verbose_name = 'Email Message'
        verbose_name_plural = 'Email Messages'

    def __str__(self):
        return f'{self.subject} ({self.get_sent_status_display()})'


class MaintenanceRequest(models.Model):
    """Campus maintenance requests submitted by Staff and managed by Admin."""

    CATEGORY_ELECTRICAL = 'electrical'
    CATEGORY_PLUMBING = 'plumbing'
    CATEGORY_IT = 'it_network'
    CATEGORY_FURNITURE = 'furniture'
    CATEGORY_CLEANING = 'cleaning'
    CATEGORY_OTHER = 'other'

    CATEGORY_CHOICES = (
        (CATEGORY_ELECTRICAL, 'Electrical'),
        (CATEGORY_PLUMBING, 'Plumbing'),
        (CATEGORY_IT, 'IT & Network'),
        (CATEGORY_FURNITURE, 'Furniture / Classroom'),
        (CATEGORY_CLEANING, 'Cleaning / Sanitation'),
        (CATEGORY_OTHER, 'Other'),
    )

    PRIORITY_LOW = 'low'
    PRIORITY_MEDIUM = 'medium'
    PRIORITY_HIGH = 'high'
    PRIORITY_URGENT = 'urgent'

    PRIORITY_CHOICES = (
        (PRIORITY_LOW, 'Low'),
        (PRIORITY_MEDIUM, 'Medium'),
        (PRIORITY_HIGH, 'High'),
        (PRIORITY_URGENT, 'Urgent'),
    )

    STATUS_PENDING = 'pending'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_RESOLVED = 'resolved'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending'),
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_REJECTED, 'Rejected'),
    )

    title = models.CharField(max_length=200)
    description = models.TextField()
    location = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default=CATEGORY_OTHER)
    priority = models.CharField(max_length=15, choices=PRIORITY_CHOICES, default=PRIORITY_MEDIUM)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    submitted_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='submitted_maintenance_requests',
    )
    assigned_to = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_maintenance_requests',
        limit_choices_to={'role': User.ROLE_ADMIN},
    )
    admin_remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Maintenance Request'
        verbose_name_plural = 'Maintenance Requests'

    def __str__(self):
        return f'#{self.pk} - {self.title} ({self.get_status_display()})'

    @property
    def status_badge_class(self):
        mapping = {
            self.STATUS_PENDING: 'bg-warning-subtle text-dark border border-warning-subtle',
            self.STATUS_IN_PROGRESS: 'bg-info-subtle text-info-emphasis border border-info-subtle',
            self.STATUS_RESOLVED: 'bg-success-subtle text-success border border-success-subtle',
            self.STATUS_REJECTED: 'bg-danger-subtle text-danger border border-danger-subtle',
        }
        return mapping.get(self.status, 'bg-secondary-subtle text-secondary')

    @property
    def priority_badge_class(self):
        mapping = {
            self.PRIORITY_LOW: 'bg-secondary-subtle text-secondary',
            self.PRIORITY_MEDIUM: 'bg-primary-subtle text-primary',
            self.PRIORITY_HIGH: 'bg-warning-subtle text-dark',
            self.PRIORITY_URGENT: 'bg-danger text-white',
        }
        return mapping.get(self.priority, 'bg-secondary-subtle text-secondary')


class FeeRecord(models.Model):
    """Student fee records managed by Staff."""

    TYPE_TUITION = 'tuition'
    TYPE_EXAM = 'exam'
    TYPE_LIBRARY = 'library'
    TYPE_HOSTEL = 'hostel'
    TYPE_TRANSPORT = 'transport'
    TYPE_OTHER = 'other'

    TYPE_CHOICES = (
        (TYPE_TUITION, 'Tuition Fee'),
        (TYPE_EXAM, 'Exam Fee'),
        (TYPE_LIBRARY, 'Library Fee'),
        (TYPE_HOSTEL, 'Hostel Fee'),
        (TYPE_TRANSPORT, 'Transport Fee'),
        (TYPE_OTHER, 'Other Fee'),
    )

    STATUS_PENDING = 'pending'
    STATUS_PARTIAL = 'partial'
    STATUS_PAID = 'paid'
    STATUS_OVERDUE = 'overdue'

    STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending'),
        (STATUS_PARTIAL, 'Partial'),
        (STATUS_PAID, 'Paid'),
        (STATUS_OVERDUE, 'Overdue'),
    )

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='fee_records',
    )
    title = models.CharField(max_length=200)
    fee_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_TUITION)
    academic_year = models.CharField(max_length=20, default='2026-2027')
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )
    paid_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    due_date = models.DateField()
    paid_date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    transaction_ref = models.CharField(max_length=100, blank=True)
    remarks = models.TextField(blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_fee_records',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-due_date', '-created_at']
        verbose_name = 'Fee Record'
        verbose_name_plural = 'Fee Records'

    def __str__(self):
        return f'{self.student.roll_number} - {self.title} ({self.get_status_display()})'

    @property
    def balance_amount(self):
        return max(Decimal('0.00'), self.amount - self.paid_amount)

    @property
    def status_badge_class(self):
        mapping = {
            self.STATUS_PENDING: 'bg-warning-subtle text-dark border border-warning-subtle',
            self.STATUS_PARTIAL: 'bg-info-subtle text-info-emphasis border border-info-subtle',
            self.STATUS_PAID: 'bg-success-subtle text-success border border-success-subtle',
            self.STATUS_OVERDUE: 'bg-danger-subtle text-danger border border-danger-subtle',
        }
        return mapping.get(self.status, 'bg-secondary-subtle text-secondary')

    def sync_status(self):
        if self.paid_amount >= self.amount:
            self.status = self.STATUS_PAID
            if not self.paid_date:
                self.paid_date = timezone.localdate()
        elif self.paid_amount > Decimal('0.00'):
            self.status = self.STATUS_PARTIAL
        elif self.due_date and self.due_date < timezone.localdate():
            self.status = self.STATUS_OVERDUE
        else:
            self.status = self.STATUS_PENDING


class Event(models.Model):
    """College events created, edited, deleted, and published by Staff."""

    title = models.CharField(max_length=200)
    description = models.TextField()
    event_date = models.DateField()
    event_time = models.TimeField(blank=True, null=True)
    venue = models.CharField(max_length=200, blank=True, default='Main Auditorium')
    organizer = models.CharField(max_length=150, blank=True, default='College Connect')
    max_participants = models.PositiveIntegerField(blank=True, null=True)
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_events',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['event_date', 'event_time']
        verbose_name = 'Event'
        verbose_name_plural = 'Events'

    def __str__(self):
        return f'{self.title} ({self.event_date})'

    @property
    def is_upcoming(self):
        return self.event_date >= timezone.localdate()

    @property
    def approved_count(self):
        return self.registrations.filter(status=EventRegistration.STATUS_APPROVED).count()

    @property
    def pending_count(self):
        return self.registrations.filter(status=EventRegistration.STATUS_PENDING).count()


class EventRegistration(models.Model):
    """Student event registrations (submitted via Flutter in Stage 2; reviewed by Staff)."""

    STATUS_PENDING = 'pending'
    STATUS_APPROVED = 'approved'
    STATUS_REJECTED = 'rejected'

    STATUS_CHOICES = (
        (STATUS_PENDING, 'Pending'),
        (STATUS_APPROVED, 'Approved'),
        (STATUS_REJECTED, 'Rejected'),
    )

    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='registrations',
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='event_registrations',
    )
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    remarks = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_registrations',
    )
    applied_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-applied_at']
        unique_together = ('event', 'student')
        verbose_name = 'Event Registration'
        verbose_name_plural = 'Event Registrations'

    def __str__(self):
        return f'{self.student.roll_number} -> {self.event.title} ({self.get_status_display()})'

    @property
    def status_badge_class(self):
        mapping = {
            self.STATUS_PENDING: 'bg-warning-subtle text-dark border border-warning-subtle',
            self.STATUS_APPROVED: 'bg-success-subtle text-success border border-success-subtle',
            self.STATUS_REJECTED: 'bg-danger-subtle text-danger border border-danger-subtle',
        }
        return mapping.get(self.status, 'bg-secondary-subtle text-secondary')


class Book(models.Model):
    """Library book catalog managed by Staff."""

    title = models.CharField(max_length=255)
    author = models.CharField(max_length=200)
    isbn = models.CharField(max_length=30, blank=True, unique=True, null=True)
    category = models.CharField(max_length=100, blank=True, default='General')
    publisher = models.CharField(max_length=150, blank=True)
    total_copies = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    available_copies = models.PositiveIntegerField(default=1)
    is_available = models.BooleanField(default=True)
    shelf_location = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    added_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='added_books',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title']
        verbose_name = 'Book'
        verbose_name_plural = 'Books'

    def __str__(self):
        return f'{self.title} by {self.author}'

    def save(self, *args, **kwargs):
        if self.available_copies > self.total_copies:
            self.available_copies = self.total_copies
        self.is_available = self.available_copies > 0 and self.is_available
        super().save(*args, **kwargs)

    @property
    def average_rating(self):
        avg = self.reviews.aggregate(avg=Avg('rating'))['avg']
        return round(avg, 1) if avg is not None else None


class BookReview(models.Model):
    """Student reviews for library books (submitted via Flutter in Stage 2)."""

    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='reviews',
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='book_reviews',
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ('book', 'student')
        verbose_name = 'Book Review'
        verbose_name_plural = 'Book Reviews'

    def __str__(self):
        return f'{self.book.title} - {self.rating}/5 by {self.student.user.display_name}'


class ActivityLog(models.Model):
    """System-wide audit log monitored by Admin."""

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='activity_logs',
    )
    action = models.CharField(max_length=100, db_index=True)
    module = models.CharField(max_length=100, default='System', db_index=True)
    description = models.TextField()
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Activity Log'
        verbose_name_plural = 'Activity Logs'

    def __str__(self):
        actor = self.user.username if self.user else 'System'
        return f'{self.created_at:%Y-%m-%d %H:%M} | {actor} | {self.action}'
