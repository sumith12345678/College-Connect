"""Django admin registrations for Stage 2 models in college_users."""

from django.contrib import admin

from .models import (
    Attendance,
    Exam,
    Mark,
    NotificationRead,
    StudentSkill,
    Subject,
    TeacherBookReview,
    TeacherMessage,
)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'teacher', 'created_at')
    search_fields = ('code', 'name', 'teacher__user__first_name', 'teacher__employee_id')


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ('name', 'date', 'maximum_marks', 'created_at')
    list_filter = ('date',)
    search_fields = ('name',)


@admin.register(Mark)
class MarkAdmin(admin.ModelAdmin):
    list_display = ('student', 'subject', 'exam', 'marks_obtained', 'entered_by', 'updated_at')
    list_filter = ('exam', 'subject')
    search_fields = ('student__roll_number', 'student__user__first_name', 'subject__code', 'exam__name')


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('student', 'date', 'status', 'marked_by', 'updated_at')
    list_filter = ('status', 'date')
    search_fields = ('student__roll_number', 'student__user__first_name')


@admin.register(StudentSkill)
class StudentSkillAdmin(admin.ModelAdmin):
    list_display = ('student', 'skill_name', 'level', 'created_at')
    list_filter = ('level',)
    search_fields = ('student__roll_number', 'skill_name', 'description')


@admin.register(TeacherMessage)
class TeacherMessageAdmin(admin.ModelAdmin):
    list_display = ('subject', 'teacher', 'created_at')
    search_fields = ('subject', 'body', 'teacher__user__first_name')
    filter_horizontal = ('students',)


@admin.register(NotificationRead)
class NotificationReadAdmin(admin.ModelAdmin):
    list_display = ('notification', 'user', 'read_at')
    search_fields = ('user__username', 'notification__title')


@admin.register(TeacherBookReview)
class TeacherBookReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'teacher', 'rating', 'created_at')
    list_filter = ('rating',)
    search_fields = ('book__title', 'teacher__employee_id', 'comment')
