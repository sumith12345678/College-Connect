"""
Models for College Connect - Stage 2 (college_users app).

Reuses Stage 1 models from college_admin (User, StudentProfile, TeacherProfile,
Notification, PTAMeeting, Event, EventRegistration, Book, BookReview) without
modifying college_admin.

New models:
- Subject: academic subject assigned to a teacher
- Exam: exam metadata (name, date, maximum marks)
- Mark: student subject-wise marks (unique per student, subject, exam)
- Attendance: daily student attendance (unique per student, date)
- StudentSkill: student self-managed skills
- TeacherMessage: messages sent by a teacher to selected students
- NotificationRead: tracks read/unread status per user & notification
- TeacherBookReview: allows teachers to review books without altering Stage 1 BookReview
"""

from decimal import Decimal
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from college_admin.models import Book, Notification, StudentProfile, TeacherProfile


class Subject(models.Model):
    """Academic subject taught by a teacher."""

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=30, unique=True)
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='subjects',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['code', 'name']
        verbose_name = 'Subject'
        verbose_name_plural = 'Subjects'

    def __str__(self):
        return f'{self.code} - {self.name}'


class Exam(models.Model):
    """Examination definition."""

    name = models.CharField(max_length=150)
    date = models.DateField()
    maximum_marks = models.PositiveIntegerField(
        default=100,
        validators=[MinValueValidator(1)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', 'name']
        verbose_name = 'Exam'
        verbose_name_plural = 'Exams'

    def __str__(self):
        return f'{self.name} ({self.date})'


class Mark(models.Model):
    """Subject-wise marks for a student in an exam (unique per student, subject, exam)."""

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='marks',
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='marks',
    )
    exam = models.ForeignKey(
        Exam,
        on_delete=models.CASCADE,
        related_name='marks',
    )
    marks_obtained = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='entered_marks',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-exam__date', 'subject__name']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'subject', 'exam'],
                name='unique_mark_per_student_subject_exam',
            )
        ]
        verbose_name = 'Mark'
        verbose_name_plural = 'Marks'

    def __str__(self):
        return f'{self.student.roll_number} | {self.subject.code} | {self.exam.name}: {self.marks_obtained}'


class Attendance(models.Model):
    """Daily attendance record for a student (unique per student and date)."""

    STATUS_PRESENT = 'present'
    STATUS_ABSENT = 'absent'
    STATUS_LATE = 'late'

    STATUS_CHOICES = (
        (STATUS_PRESENT, 'Present'),
        (STATUS_ABSENT, 'Absent'),
        (STATUS_LATE, 'Late'),
    )

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    date = models.DateField(db_index=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PRESENT)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_attendance',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'student__roll_number']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'date'],
                name='unique_attendance_per_student_date',
            )
        ]
        verbose_name = 'Attendance'
        verbose_name_plural = 'Attendance Records'

    def __str__(self):
        return f'{self.student.roll_number} | {self.date} | {self.status}'


class StudentSkill(models.Model):
    """Skills added and managed by a student."""

    LEVEL_BEGINNER = 'beginner'
    LEVEL_INTERMEDIATE = 'intermediate'
    LEVEL_ADVANCED = 'advanced'

    LEVEL_CHOICES = (
        (LEVEL_BEGINNER, 'Beginner'),
        (LEVEL_INTERMEDIATE, 'Intermediate'),
        (LEVEL_ADVANCED, 'Advanced'),
    )

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='skills',
    )
    skill_name = models.CharField(max_length=120)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default=LEVEL_BEGINNER)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['skill_name']
        verbose_name = 'Student Skill'
        verbose_name_plural = 'Student Skills'

    def __str__(self):
        return f'{self.student.roll_number} - {self.skill_name} ({self.level})'


class TeacherMessage(models.Model):
    """Messages sent by a teacher to one or more students."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='sent_teacher_messages',
    )
    students = models.ManyToManyField(
        StudentProfile,
        related_name='received_teacher_messages',
    )
    subject = models.CharField(max_length=200)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Teacher Message'
        verbose_name_plural = 'Teacher Messages'

    def __str__(self):
        return f'{self.teacher.employee_id}: {self.subject}'


class NotificationRead(models.Model):
    """Tracks which mobile users have read each Stage 1 Notification."""

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name='read_receipts',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notification_reads',
    )
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['notification', 'user'],
                name='unique_notification_read_per_user',
            )
        ]
        verbose_name = 'Notification Read'
        verbose_name_plural = 'Notification Reads'

    def __str__(self):
        return f'{self.user.username} read #{self.notification_id}'


class TeacherBookReview(models.Model):
    """Book reviews submitted by Teachers (keeps Stage 1 BookReview untouched)."""

    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='teacher_reviews',
    )
    teacher = models.ForeignKey(
        TeacherProfile,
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
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'teacher'],
                name='unique_teacher_review_per_book',
            )
        ]
        verbose_name = 'Teacher Book Review'
        verbose_name_plural = 'Teacher Book Reviews'

    def __str__(self):
        return f'{self.book.title} - {self.rating}/5 by {self.teacher.user.display_name}'
