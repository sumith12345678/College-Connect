"""
Principal (Role 3) views for College Connect - Stage 1.

Covers:
- Principal dashboard (counts of students, teachers, staff, parents; upcoming PTA & events)
- Lists with AJAX search & pagination: teachers, staff, parents, students
- Notifications: list, send notifications to teachers / announcements / urgent alerts
- PTA meetings: list, schedule & publish with parent notification
- Events (view only)
- Maintenance requests (view only)

No forms.py is used — validation is implemented directly in this module.
"""

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import (
    clean_str,
    log_activity,
    paginate_queryset,
    parse_date,
    parse_time,
    role_required,
)
from .models import Event, MaintenanceRequest, Notification, PTAMeeting, User


@role_required(User.ROLE_PRINCIPAL)
def dashboard_view(request):
    today = timezone.localdate()
    counts = {
        'students': User.objects.filter(role=User.ROLE_STUDENT).count(),
        'teachers': User.objects.filter(role=User.ROLE_TEACHER).count(),
        'staff': User.objects.filter(role=User.ROLE_STAFF).count(),
        'parents': User.objects.filter(role=User.ROLE_PARENT).count(),
    }
    upcoming_pta = PTAMeeting.objects.filter(meeting_date__gte=today).order_by('meeting_date', 'meeting_time')[:5]
    upcoming_events = Event.objects.filter(event_date__gte=today, is_published=True).order_by('event_date')[:5]
    recent_notifications = Notification.objects.select_related('sender')[:5]
    open_maintenance = MaintenanceRequest.objects.filter(
        status__in=[MaintenanceRequest.STATUS_PENDING, MaintenanceRequest.STATUS_IN_PROGRESS]
    ).count()

    return render(
        request,
        'principal/dashboard.html',
        {
            'page_title': 'Principal Dashboard',
            'counts': counts,
            'upcoming_pta': upcoming_pta,
            'upcoming_events': upcoming_events,
            'recent_notifications': recent_notifications,
            'open_maintenance': open_maintenance,
        },
    )


@role_required(User.ROLE_PRINCIPAL)
def teacher_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = User.objects.filter(role=User.ROLE_TEACHER).select_related('teacher_profile')
    if search:
        qs = qs.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(teacher_profile__employee_id__icontains=search)
            | Q(teacher_profile__department__icontains=search)
            | Q(teacher_profile__designation__icontains=search)
        )
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/teacher_list.html',
        {'page_title': 'Teachers Directory', 'page_obj': page_obj, 'search': search},
    )


@role_required(User.ROLE_PRINCIPAL)
def staff_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = User.objects.filter(role=User.ROLE_STAFF).select_related('staff_profile')
    if search:
        qs = qs.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(staff_profile__employee_id__icontains=search)
            | Q(staff_profile__department__icontains=search)
            | Q(staff_profile__designation__icontains=search)
        )
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/staff_list.html',
        {'page_title': 'Staff Directory', 'page_obj': page_obj, 'search': search},
    )


@role_required(User.ROLE_PRINCIPAL)
def parent_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = User.objects.filter(role=User.ROLE_PARENT).prefetch_related('children_profiles__user')
    if search:
        qs = qs.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(phone__icontains=search)
            | Q(children_profiles__roll_number__icontains=search)
        ).distinct()
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/parent_list.html',
        {'page_title': 'Parents Directory', 'page_obj': page_obj, 'search': search},
    )


@role_required(User.ROLE_PRINCIPAL)
def student_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = User.objects.filter(role=User.ROLE_STUDENT).select_related('student_profile').prefetch_related('student_profile__parents')
    if search:
        qs = qs.filter(
            Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(username__icontains=search)
            | Q(email__icontains=search)
            | Q(student_profile__roll_number__icontains=search)
            | Q(student_profile__department__icontains=search)
            | Q(student_profile__batch__icontains=search)
        )
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/student_list.html',
        {'page_title': 'Students Directory', 'page_obj': page_obj, 'search': search},
    )


@role_required(User.ROLE_PRINCIPAL)
def notification_list_view(request):
    search = clean_str(request.GET, 'q')
    type_filter = clean_str(request.GET, 'type')
    qs = Notification.objects.select_related('sender').all()
    if type_filter:
        qs = qs.filter(notification_type=type_filter)
    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(message__icontains=search))
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/notification_list.html',
        {
            'page_title': 'Sent Notifications',
            'page_obj': page_obj,
            'search': search,
            'type_filter': type_filter,
            'type_choices': Notification.TYPE_CHOICES,
        },
    )


@role_required(User.ROLE_PRINCIPAL)
def notification_create_view(request):
    form_data = {
        'title': '',
        'message': '',
        'notification_type': request.GET.get('type', Notification.TYPE_ANNOUNCEMENT),
        'audience': Notification.AUDIENCE_ALL,
        'is_urgent': False,
        'is_published': True,
    }
    errors = {}

    if request.method == 'POST':
        form_data = {
            'title': clean_str(request.POST, 'title'),
            'message': clean_str(request.POST, 'message'),
            'notification_type': clean_str(request.POST, 'notification_type'),
            'audience': clean_str(request.POST, 'audience'),
            'is_urgent': request.POST.get('is_urgent') == 'on',
            'is_published': request.POST.get('is_published') == 'on',
        }

        valid_types = [t[0] for t in Notification.TYPE_CHOICES]
        valid_audiences = [a[0] for a in Notification.AUDIENCE_CHOICES]

        if not form_data['title']:
            errors['title'] = 'Notification title is required.'
        elif len(form_data['title']) < 4:
            errors['title'] = 'Title must be at least 4 characters long.'

        if not form_data['message']:
            errors['message'] = 'Notification message is required.'
        elif len(form_data['message']) < 10:
            errors['message'] = 'Please enter a more detailed message (at least 10 characters).'

        if form_data['notification_type'] not in valid_types:
            errors['notification_type'] = 'Select a valid notification type.'

        if form_data['audience'] not in valid_audiences:
            errors['audience'] = 'Select a valid target audience.'

        if not errors:
            is_urgent = form_data['is_urgent'] or form_data['notification_type'] == Notification.TYPE_URGENT
            audience = form_data['audience']
            if form_data['notification_type'] == Notification.TYPE_TEACHER:
                audience = Notification.AUDIENCE_TEACHERS
            elif form_data['notification_type'] == Notification.TYPE_PTA:
                audience = Notification.AUDIENCE_PARENTS

            note = Notification.objects.create(
                title=form_data['title'],
                message=form_data['message'],
                notification_type=form_data['notification_type'],
                audience=audience,
                sender=request.user,
                is_urgent=is_urgent,
                is_published=form_data['is_published'],
            )
            log_activity(
                request,
                action='Notification Sent',
                module='Notifications',
                description=f'Principal sent "{note.title}" ({note.get_notification_type_display()}).',
            )
            messages.success(request, 'Notification published and sent successfully.')
            return redirect('principal_notification_list')

    return render(
        request,
        'principal/notification_form.html',
        {
            'page_title': 'Send Notification',
            'form_data': form_data,
            'errors': errors,
            'type_choices': Notification.TYPE_CHOICES,
            'audience_choices': Notification.AUDIENCE_CHOICES,
        },
    )


@role_required(User.ROLE_PRINCIPAL)
def pta_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = PTAMeeting.objects.select_related('created_by').all()
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(venue__icontains=search)
            | Q(target_department__icontains=search)
            | Q(description__icontains=search)
        )
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/pta_list.html',
        {'page_title': 'PTA Meetings', 'page_obj': page_obj, 'search': search},
    )


def _save_pta_from_post(request, meeting=None):
    post = request.POST
    errors = {}
    form_data = {
        'title': clean_str(post, 'title'),
        'description': clean_str(post, 'description'),
        'meeting_date': clean_str(post, 'meeting_date'),
        'meeting_time': clean_str(post, 'meeting_time'),
        'venue': clean_str(post, 'venue'),
        'target_department': clean_str(post, 'target_department', 'All Departments'),
        'is_published': post.get('is_published') == 'on',
        'notify_parents': post.get('notify_parents') == 'on',
    }

    parsed_date = parse_date(form_data['meeting_date'])
    parsed_time = parse_time(form_data['meeting_time'])

    if not form_data['title']:
        errors['title'] = 'Meeting title is required.'
    if not form_data['description']:
        errors['description'] = 'Meeting description/agenda is required.'
    if not parsed_date:
        errors['meeting_date'] = 'Enter a valid meeting date.'
    if not parsed_time:
        errors['meeting_time'] = 'Enter a valid meeting time.'
    if not form_data['venue']:
        errors['venue'] = 'Venue is required.'

    if errors:
        return None, form_data, errors

    is_edit = meeting is not None
    obj = meeting if is_edit else PTAMeeting(created_by=request.user)
    obj.title = form_data['title']
    obj.description = form_data['description']
    obj.meeting_date = parsed_date
    obj.meeting_time = parsed_time
    obj.venue = form_data['venue']
    obj.target_department = form_data['target_department'] or 'All Departments'
    obj.is_published = form_data['is_published']
    obj.save()

    if form_data['notify_parents'] and obj.is_published:
        Notification.objects.create(
            title=f'PTA Meeting: {obj.title}',
            message=(
                f'{obj.description}\n\n'
                f'Date: {obj.meeting_date.strftime("%d %b %Y")}\n'
                f'Time: {obj.meeting_time.strftime("%I:%M %p")}\n'
                f'Venue: {obj.venue}\n'
                f'Department: {obj.target_department}'
            ),
            notification_type=Notification.TYPE_PTA,
            audience=Notification.AUDIENCE_PARENTS,
            sender=request.user,
            is_urgent=False,
            is_published=True,
        )
        obj.parents_notified = True
        obj.notified_at = timezone.now()
        obj.save(update_fields=['parents_notified', 'notified_at'])

    return obj, form_data, {}


@role_required(User.ROLE_PRINCIPAL)
def pta_create_view(request):
    form_data = {
        'title': '',
        'description': '',
        'meeting_date': '',
        'meeting_time': '10:00',
        'venue': '',
        'target_department': 'All Departments',
        'is_published': True,
        'notify_parents': True,
    }
    errors = {}

    if request.method == 'POST':
        meeting, form_data, errors = _save_pta_from_post(request)
        if meeting:
            log_activity(
                request,
                action='PTA Meeting Scheduled',
                module='PTA',
                description=f'Scheduled PTA meeting "{meeting.title}" on {meeting.meeting_date}.',
            )
            msg = 'PTA meeting scheduled successfully.'
            if meeting.parents_notified:
                msg += ' Parents have been notified.'
            messages.success(request, msg)
            return redirect('principal_pta_list')

    return render(
        request,
        'principal/pta_form.html',
        {
            'page_title': 'Schedule PTA Meeting',
            'is_edit': False,
            'form_data': form_data,
            'errors': errors,
        },
    )


@role_required(User.ROLE_PRINCIPAL)
def pta_edit_view(request, pk):
    meeting = get_object_or_404(PTAMeeting, pk=pk)
    form_data = {
        'title': meeting.title,
        'description': meeting.description,
        'meeting_date': meeting.meeting_date.isoformat(),
        'meeting_time': meeting.meeting_time.strftime('%H:%M'),
        'venue': meeting.venue,
        'target_department': meeting.target_department,
        'is_published': meeting.is_published,
        'notify_parents': False,
    }
    errors = {}

    if request.method == 'POST':
        updated, form_data, errors = _save_pta_from_post(request, meeting=meeting)
        if updated:
            log_activity(
                request,
                action='PTA Meeting Updated',
                module='PTA',
                description=f'Updated PTA meeting "{updated.title}".',
            )
            messages.success(request, 'PTA meeting updated successfully.')
            return redirect('principal_pta_list')

    return render(
        request,
        'principal/pta_form.html',
        {
            'page_title': f'Edit PTA Meeting: {meeting.title}',
            'is_edit': True,
            'meeting': meeting,
            'form_data': form_data,
            'errors': errors,
        },
    )


@role_required(User.ROLE_PRINCIPAL)
@require_POST
def pta_notify_view(request, pk):
    meeting = get_object_or_404(PTAMeeting, pk=pk)
    if not meeting.is_published:
        meeting.is_published = True
    Notification.objects.create(
        title=f'PTA Meeting Reminder: {meeting.title}',
        message=(
            f'{meeting.description}\n\n'
            f'Date: {meeting.meeting_date.strftime("%d %b %Y")}\n'
            f'Time: {meeting.meeting_time.strftime("%I:%M %p")}\n'
            f'Venue: {meeting.venue}'
        ),
        notification_type=Notification.TYPE_PTA,
        audience=Notification.AUDIENCE_PARENTS,
        sender=request.user,
        is_published=True,
    )
    meeting.parents_notified = True
    meeting.notified_at = timezone.now()
    meeting.save(update_fields=['is_published', 'parents_notified', 'notified_at'])
    log_activity(
        request,
        action='PTA Parents Notified',
        module='PTA',
        description=f'Principal sent parent alert for PTA meeting "{meeting.title}".',
    )
    messages.success(request, f'Parents have been notified about "{meeting.title}".')
    return redirect('principal_pta_list')


@role_required(User.ROLE_PRINCIPAL)
@require_POST
def pta_delete_view(request, pk):
    meeting = get_object_or_404(PTAMeeting, pk=pk)
    title = meeting.title
    meeting.delete()
    log_activity(
        request,
        action='PTA Meeting Deleted',
        module='PTA',
        description=f'Deleted PTA meeting "{title}".',
    )
    messages.success(request, f'PTA meeting "{title}" deleted.')
    return redirect('principal_pta_list')


@role_required(User.ROLE_PRINCIPAL)
def event_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = Event.objects.select_related('created_by').all()
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(venue__icontains=search)
        )
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/event_list.html',
        {'page_title': 'College Events', 'page_obj': page_obj, 'search': search},
    )


@role_required(User.ROLE_PRINCIPAL)
def maintenance_list_view(request):
    search = clean_str(request.GET, 'q')
    status_filter = clean_str(request.GET, 'status')
    qs = MaintenanceRequest.objects.select_related('submitted_by', 'assigned_to').all()
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(location__icontains=search)
            | Q(description__icontains=search)
            | Q(submitted_by__first_name__icontains=search)
        )
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'principal/maintenance_list.html',
        {
            'page_title': 'Maintenance Requests',
            'page_obj': page_obj,
            'search': search,
            'status_filter': status_filter,
            'status_choices': MaintenanceRequest.STATUS_CHOICES,
        },
    )
