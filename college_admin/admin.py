"""Django admin registrations for college_admin models."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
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


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'is_active', 'date_joined')
    list_filter = ('role', 'is_active', 'is_staff', 'is_superuser')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'phone')
    fieldsets = BaseUserAdmin.fieldsets + (
        ('College Connect Profile', {'fields': ('role', 'phone', 'address', 'profile_picture')}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('College Connect Profile', {'fields': ('role', 'email', 'first_name', 'last_name', 'phone')}),
    )


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('roll_number', 'user', 'department', 'semester', 'batch')
    list_filter = ('department', 'semester', 'batch')
    search_fields = ('roll_number', 'user__username', 'user__first_name', 'user__last_name', 'user__email')
    filter_horizontal = ('parents',)


@admin.register(TeacherProfile)
class TeacherProfileAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'user', 'department', 'designation', 'joining_date')
    list_filter = ('department', 'designation')
    search_fields = ('employee_id', 'user__username', 'user__first_name', 'user__last_name')


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'user', 'department', 'designation', 'joining_date')
    list_filter = ('department',)
    search_fields = ('employee_id', 'user__username', 'user__first_name', 'user__last_name')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'notification_type', 'audience', 'is_urgent', 'is_published', 'sender', 'created_at')
    list_filter = ('notification_type', 'audience', 'is_urgent', 'is_published')
    search_fields = ('title', 'message')


@admin.register(PTAMeeting)
class PTAMeetingAdmin(admin.ModelAdmin):
    list_display = ('title', 'meeting_date', 'meeting_time', 'venue', 'is_published', 'parents_notified')
    list_filter = ('is_published', 'parents_notified', 'meeting_date')
    search_fields = ('title', 'venue', 'target_department')


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('subject', 'recipient_group', 'recipient_count', 'sent_status', 'sender', 'sent_at')
    list_filter = ('recipient_group', 'sent_status')
    search_fields = ('subject', 'body', 'recipient_emails')


@admin.register(MaintenanceRequest)
class MaintenanceRequestAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'category', 'priority', 'status', 'submitted_by', 'created_at')
    list_filter = ('status', 'priority', 'category')
    search_fields = ('title', 'description', 'location')


@admin.register(FeeRecord)
class FeeRecordAdmin(admin.ModelAdmin):
    list_display = ('student', 'title', 'fee_type', 'amount', 'paid_amount', 'due_date', 'status')
    list_filter = ('status', 'fee_type', 'academic_year')
    search_fields = ('student__roll_number', 'student__user__first_name', 'title', 'transaction_ref')


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'event_date', 'venue', 'is_published', 'created_by')
    list_filter = ('is_published', 'event_date')
    search_fields = ('title', 'description', 'venue')


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ('event', 'student', 'status', 'applied_at', 'reviewed_by')
    list_filter = ('status', 'event')
    search_fields = ('event__title', 'student__roll_number', 'student__user__first_name')


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'isbn', 'category', 'available_copies', 'total_copies', 'is_available')
    list_filter = ('is_available', 'category')
    search_fields = ('title', 'author', 'isbn')


@admin.register(BookReview)
class BookReviewAdmin(admin.ModelAdmin):
    list_display = ('book', 'student', 'rating', 'created_at')
    list_filter = ('rating',)
    search_fields = ('book__title', 'student__roll_number', 'comment')


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'module', 'ip_address')
    list_filter = ('module', 'action')
    search_fields = ('user__username', 'action', 'description')
    readonly_fields = ('created_at',)
