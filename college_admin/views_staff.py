"""
Staff (Role 2) views for College Connect - Stage 1.

Covers:
- Staff dashboard (upcoming events, own maintenance requests, fee summary, book count)
- Email messages via Gmail SMTP + sent history
- Own maintenance requests (list, create, detail)
- Student fee records (list, add, edit, detail, delete)
- College events (list, create, edit, detail, delete, publish toggle)
- Event registrations (list + AJAX approve/reject)
- Library books (list, add, edit, detail with reviews, delete)

No forms.py is used — validation is implemented directly in this module.
"""

import json
from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.core.mail import EmailMessage
from django.db.models import Avg, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .decorators import (
    clean_str,
    log_activity,
    paginate_queryset,
    parse_date,
    parse_decimal,
    parse_positive_int,
    parse_time,
    role_required,
)
from .models import (
    Book,
    Event,
    EventRegistration,
    FeeRecord,
    MaintenanceRequest,
    Message,
    StudentProfile,
    User,
)


@role_required(User.ROLE_STAFF)
def dashboard_view(request):
    today = timezone.localdate()
    upcoming_events = Event.objects.filter(event_date__gte=today).order_by('event_date')[:5]
    own_maintenance = MaintenanceRequest.objects.filter(submitted_by=request.user)[:5]
    own_pending_count = MaintenanceRequest.objects.filter(
        submitted_by=request.user,
        status=MaintenanceRequest.STATUS_PENDING,
    ).count()

    fee_totals = FeeRecord.objects.aggregate(
        total_billed=Sum('amount'),
        total_collected=Sum('paid_amount'),
    )
    total_billed = fee_totals['total_billed'] or Decimal('0.00')
    total_collected = fee_totals['total_collected'] or Decimal('0.00')
    fee_summary = {
        'total_billed': total_billed,
        'total_collected': total_collected,
        'pending_amount': max(Decimal('0.00'), total_billed - total_collected),
        'paid_count': FeeRecord.objects.filter(status=FeeRecord.STATUS_PAID).count(),
        'pending_count': FeeRecord.objects.filter(
            status__in=[FeeRecord.STATUS_PENDING, FeeRecord.STATUS_PARTIAL, FeeRecord.STATUS_OVERDUE]
        ).count(),
    }

    book_count = Book.objects.count()
    available_books = Book.objects.filter(is_available=True).count()
    pending_registrations = EventRegistration.objects.filter(status=EventRegistration.STATUS_PENDING).count()

    return render(
        request,
        'staff/dashboard.html',
        {
            'page_title': 'Staff Dashboard',
            'upcoming_events': upcoming_events,
            'own_maintenance': own_maintenance,
            'own_pending_count': own_pending_count,
            'fee_summary': fee_summary,
            'book_count': book_count,
            'available_books': available_books,
            'pending_registrations': pending_registrations,
        },
    )


# ------------------------------------------------------------------------------
# Email Messages (Gmail SMTP)
# ------------------------------------------------------------------------------

@role_required(User.ROLE_STAFF)
def message_list_view(request):
    search = clean_str(request.GET, 'q')
    group_filter = clean_str(request.GET, 'group')

    qs = Message.objects.filter(sender=request.user)
    if group_filter:
        qs = qs.filter(recipient_group=group_filter)
    if search:
        qs = qs.filter(
            Q(subject__icontains=search)
            | Q(body__icontains=search)
            | Q(recipient_emails__icontains=search)
        )

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'staff/message_list.html',
        {
            'page_title': 'Sent Messages',
            'page_obj': page_obj,
            'search': search,
            'group_filter': group_filter,
            'group_choices': Message.GROUP_CHOICES,
        },
    )


@role_required(User.ROLE_STAFF)
def message_compose_view(request):
    form_data = {
        'subject': '',
        'body': '',
        'recipient_group': Message.GROUP_STUDENTS,
        'recipient_ids': [],
    }
    errors = {}

    if request.method == 'POST':
        form_data = {
            'subject': clean_str(request.POST, 'subject'),
            'body': clean_str(request.POST, 'body'),
            'recipient_group': clean_str(request.POST, 'recipient_group'),
            'recipient_ids': [int(x) for x in request.POST.getlist('recipient_ids') if x.isdigit()],
        }

        valid_groups = [g[0] for g in Message.GROUP_CHOICES]
        if not form_data['subject']:
            errors['subject'] = 'Email subject is required.'
        if not form_data['body']:
            errors['body'] = 'Message body is required.'
        if form_data['recipient_group'] not in valid_groups:
            errors['recipient_group'] = 'Select a valid recipient group.'

        target_users = User.objects.none()
        if not errors:
            if form_data['recipient_group'] == Message.GROUP_STUDENTS:
                target_users = User.objects.filter(role=User.ROLE_STUDENT, is_active=True).exclude(email='')
            elif form_data['recipient_group'] == Message.GROUP_TEACHERS:
                target_users = User.objects.filter(role=User.ROLE_TEACHER, is_active=True).exclude(email='')
            elif form_data['recipient_group'] == Message.GROUP_BOTH:
                target_users = User.objects.filter(
                    role__in=[User.ROLE_STUDENT, User.ROLE_TEACHER],
                    is_active=True,
                ).exclude(email='')
            elif form_data['recipient_group'] == Message.GROUP_CUSTOM:
                if not form_data['recipient_ids']:
                    errors['recipient_ids'] = 'Please select at least one recipient.'
                else:
                    target_users = User.objects.filter(
                        pk__in=form_data['recipient_ids'],
                        role__in=[User.ROLE_STUDENT, User.ROLE_TEACHER],
                        is_active=True,
                    ).exclude(email='')

        if not errors and not target_users.exists():
            errors['recipient_group'] = 'No active recipients with email addresses found for this group.'

        if not errors:
            recipients_list = list(target_users)
            emails = [u.email for u in recipients_list]
            sent_status = Message.STATUS_SENT
            err_text = ''

            try:
                email_message = EmailMessage(
                    subject=form_data['subject'],
                    body=form_data['body'],
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[settings.DEFAULT_FROM_EMAIL],
                    bcc=emails,
                )
                sent_count = email_message.send(fail_silently=False)
                if sent_count == 0:
                    sent_status = Message.STATUS_FAILED
                    err_text = 'Mail server reported 0 messages sent.'
            except Exception as exc:
                sent_status = Message.STATUS_FAILED
                err_text = str(exc)

            msg_obj = Message.objects.create(
                sender=request.user,
                subject=form_data['subject'],
                body=form_data['body'],
                recipient_group=form_data['recipient_group'],
                recipient_emails=', '.join(emails),
                recipient_count=len(emails),
                sent_status=sent_status,
                error_message=err_text,
            )
            msg_obj.recipients.set(recipients_list)

            log_activity(
                request,
                action='Email Sent' if sent_status == Message.STATUS_SENT else 'Email Failed',
                module='Messages',
                description=f'"{msg_obj.subject}" to {len(emails)} recipients ({msg_obj.get_sent_status_display()}).',
            )

            if sent_status == Message.STATUS_SENT:
                messages.success(request, f'Email sent to {len(emails)} recipient(s) successfully.')
            else:
                messages.warning(request, f'Message logged, but email delivery failed: {err_text}')
            return redirect('staff_message_list')

    selectable_users = User.objects.filter(
        role__in=[User.ROLE_STUDENT, User.ROLE_TEACHER],
        is_active=True,
    ).order_by('role', 'first_name', 'username')

    return render(
        request,
        'staff/message_form.html',
        {
            'page_title': 'Compose Email',
            'form_data': form_data,
            'errors': errors,
            'group_choices': Message.GROUP_CHOICES,
            'selectable_users': selectable_users,
            'email_backend_notice': (
                'Console backend active (dev mode)'
                if 'console' in settings.EMAIL_BACKEND
                else 'Gmail SMTP active'
            ),
        },
    )


# ------------------------------------------------------------------------------
# Maintenance Requests (Staff submits & tracks own requests)
# ------------------------------------------------------------------------------

@role_required(User.ROLE_STAFF)
def maintenance_list_view(request):
    search = clean_str(request.GET, 'q')
    status_filter = clean_str(request.GET, 'status')

    qs = MaintenanceRequest.objects.filter(submitted_by=request.user).select_related('assigned_to')
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(location__icontains=search)
            | Q(description__icontains=search)
        )

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'staff/maintenance_list.html',
        {
            'page_title': 'My Maintenance Requests',
            'page_obj': page_obj,
            'search': search,
            'status_filter': status_filter,
            'status_choices': MaintenanceRequest.STATUS_CHOICES,
        },
    )


@role_required(User.ROLE_STAFF)
def maintenance_create_view(request):
    form_data = {
        'title': '',
        'description': '',
        'location': '',
        'category': MaintenanceRequest.CATEGORY_OTHER,
        'priority': MaintenanceRequest.PRIORITY_MEDIUM,
    }
    errors = {}

    if request.method == 'POST':
        form_data = {
            'title': clean_str(request.POST, 'title'),
            'description': clean_str(request.POST, 'description'),
            'location': clean_str(request.POST, 'location'),
            'category': clean_str(request.POST, 'category'),
            'priority': clean_str(request.POST, 'priority'),
        }

        if not form_data['title']:
            errors['title'] = 'Request title is required.'
        if not form_data['location']:
            errors['location'] = 'Location / room number is required.'
        if not form_data['description']:
            errors['description'] = 'Please describe the issue.'
        elif len(form_data['description']) < 10:
            errors['description'] = 'Description should be at least 10 characters.'
        if form_data['category'] not in [c[0] for c in MaintenanceRequest.CATEGORY_CHOICES]:
            errors['category'] = 'Select a valid category.'
        if form_data['priority'] not in [p[0] for p in MaintenanceRequest.PRIORITY_CHOICES]:
            errors['priority'] = 'Select a valid priority.'

        if not errors:
            req_obj = MaintenanceRequest.objects.create(
                title=form_data['title'],
                description=form_data['description'],
                location=form_data['location'],
                category=form_data['category'],
                priority=form_data['priority'],
                submitted_by=request.user,
            )
            log_activity(
                request,
                action='Maintenance Submitted',
                module='Maintenance',
                description=f'Staff submitted request #{req_obj.pk}: "{req_obj.title}".',
            )
            messages.success(request, f'Maintenance request #{req_obj.pk} submitted to Admin and Principal.')
            return redirect('staff_maintenance_detail', pk=req_obj.pk)

    return render(
        request,
        'staff/maintenance_form.html',
        {
            'page_title': 'New Maintenance Request',
            'form_data': form_data,
            'errors': errors,
            'category_choices': MaintenanceRequest.CATEGORY_CHOICES,
            'priority_choices': MaintenanceRequest.PRIORITY_CHOICES,
        },
    )


@role_required(User.ROLE_STAFF)
def maintenance_detail_view(request, pk):
    req_obj = get_object_or_404(
        MaintenanceRequest.objects.select_related('submitted_by', 'assigned_to'),
        pk=pk,
        submitted_by=request.user,
    )
    return render(
        request,
        'staff/maintenance_detail.html',
        {'page_title': f'Maintenance Request #{req_obj.pk}', 'req_obj': req_obj},
    )


# ------------------------------------------------------------------------------
# Student Fee Records
# ------------------------------------------------------------------------------

@role_required(User.ROLE_STAFF)
def fee_list_view(request):
    search = clean_str(request.GET, 'q')
    status_filter = clean_str(request.GET, 'status')
    type_filter = clean_str(request.GET, 'fee_type')

    qs = FeeRecord.objects.select_related('student__user', 'created_by').all()
    if status_filter:
        qs = qs.filter(status=status_filter)
    if type_filter:
        qs = qs.filter(fee_type=type_filter)
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(student__roll_number__icontains=search)
            | Q(student__user__first_name__icontains=search)
            | Q(student__user__last_name__icontains=search)
            | Q(transaction_ref__icontains=search)
        )

    totals = qs.aggregate(total_amount=Sum('amount'), total_paid=Sum('paid_amount'))
    total_amount = totals['total_amount'] or Decimal('0.00')
    total_paid = totals['total_paid'] or Decimal('0.00')

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'staff/fee_list.html',
        {
            'page_title': 'Student Fee Records',
            'page_obj': page_obj,
            'search': search,
            'status_filter': status_filter,
            'type_filter': type_filter,
            'status_choices': FeeRecord.STATUS_CHOICES,
            'type_choices': FeeRecord.TYPE_CHOICES,
            'total_amount': total_amount,
            'total_paid': total_paid,
            'total_balance': max(Decimal('0.00'), total_amount - total_paid),
        },
    )


def _save_fee_from_post(request, fee_obj=None):
    post = request.POST
    errors = {}
    form_data = {
        'student': clean_str(post, 'student'),
        'title': clean_str(post, 'title'),
        'fee_type': clean_str(post, 'fee_type'),
        'academic_year': clean_str(post, 'academic_year', '2026-2027'),
        'amount': clean_str(post, 'amount'),
        'paid_amount': clean_str(post, 'paid_amount', '0.00'),
        'due_date': clean_str(post, 'due_date'),
        'paid_date': clean_str(post, 'paid_date'),
        'status': clean_str(post, 'status'),
        'transaction_ref': clean_str(post, 'transaction_ref'),
        'remarks': clean_str(post, 'remarks'),
    }

    student = None
    if not form_data['student'] or not form_data['student'].isdigit():
        errors['student'] = 'Please select a student.'
    else:
        student = StudentProfile.objects.filter(pk=int(form_data['student'])).first()
        if not student:
            errors['student'] = 'Selected student was not found.'

    if not form_data['title']:
        errors['title'] = 'Fee title is required.'
    if form_data['fee_type'] not in [t[0] for t in FeeRecord.TYPE_CHOICES]:
        errors['fee_type'] = 'Select a valid fee type.'

    amount = parse_decimal(form_data['amount'])
    if amount is None or amount <= Decimal('0.00'):
        errors['amount'] = 'Enter a valid amount greater than 0.'

    paid_amount = parse_decimal(form_data['paid_amount'])
    if paid_amount is None or paid_amount < Decimal('0.00'):
        errors['paid_amount'] = 'Enter a valid paid amount (0 or greater).'
    elif amount is not None and paid_amount > amount:
        errors['paid_amount'] = 'Paid amount cannot exceed the total fee amount.'

    due_date = parse_date(form_data['due_date'])
    if not due_date:
        errors['due_date'] = 'Enter a valid due date.'

    paid_date = None
    if form_data['paid_date']:
        paid_date = parse_date(form_data['paid_date'])
        if not paid_date:
            errors['paid_date'] = 'Enter a valid payment date.'

    if errors:
        return None, form_data, errors

    obj = fee_obj if fee_obj else FeeRecord(created_by=request.user)
    obj.student = student
    obj.title = form_data['title']
    obj.fee_type = form_data['fee_type']
    obj.academic_year = form_data['academic_year'] or '2026-2027'
    obj.amount = amount
    obj.paid_amount = paid_amount
    obj.due_date = due_date
    obj.paid_date = paid_date
    obj.transaction_ref = form_data['transaction_ref']
    obj.remarks = form_data['remarks']
    obj.sync_status()
    obj.save()
    return obj, form_data, {}


@role_required(User.ROLE_STAFF)
def fee_create_view(request):
    form_data = {
        'student': request.GET.get('student', ''),
        'title': '',
        'fee_type': FeeRecord.TYPE_TUITION,
        'academic_year': '2026-2027',
        'amount': '',
        'paid_amount': '0.00',
        'due_date': '',
        'paid_date': '',
        'status': FeeRecord.STATUS_PENDING,
        'transaction_ref': '',
        'remarks': '',
    }
    errors = {}

    if request.method == 'POST':
        fee_obj, form_data, errors = _save_fee_from_post(request)
        if fee_obj:
            log_activity(
                request,
                action='Fee Record Added',
                module='Fees',
                description=f'Added fee "{fee_obj.title}" for {fee_obj.student.roll_number} ({fee_obj.amount}).',
            )
            messages.success(request, 'Fee record added successfully.')
            return redirect('staff_fee_detail', pk=fee_obj.pk)

    return render(
        request,
        'staff/fee_form.html',
        {
            'page_title': 'Add Fee Record',
            'is_edit': False,
            'form_data': form_data,
            'errors': errors,
            'students': StudentProfile.objects.select_related('user').order_by('roll_number'),
            'type_choices': FeeRecord.TYPE_CHOICES,
            'status_choices': FeeRecord.STATUS_CHOICES,
        },
    )


@role_required(User.ROLE_STAFF)
def fee_edit_view(request, pk):
    fee_obj = get_object_or_404(FeeRecord, pk=pk)
    form_data = {
        'student': str(fee_obj.student_id),
        'title': fee_obj.title,
        'fee_type': fee_obj.fee_type,
        'academic_year': fee_obj.academic_year,
        'amount': str(fee_obj.amount),
        'paid_amount': str(fee_obj.paid_amount),
        'due_date': fee_obj.due_date.isoformat(),
        'paid_date': fee_obj.paid_date.isoformat() if fee_obj.paid_date else '',
        'status': fee_obj.status,
        'transaction_ref': fee_obj.transaction_ref,
        'remarks': fee_obj.remarks,
    }
    errors = {}

    if request.method == 'POST':
        updated, form_data, errors = _save_fee_from_post(request, fee_obj=fee_obj)
        if updated:
            log_activity(
                request,
                action='Fee Record Updated',
                module='Fees',
                description=f'Updated fee "{updated.title}" for {updated.student.roll_number}.',
            )
            messages.success(request, 'Fee record updated successfully.')
            return redirect('staff_fee_detail', pk=updated.pk)

    return render(
        request,
        'staff/fee_form.html',
        {
            'page_title': f'Edit Fee: {fee_obj.title}',
            'is_edit': True,
            'fee_obj': fee_obj,
            'form_data': form_data,
            'errors': errors,
            'students': StudentProfile.objects.select_related('user').order_by('roll_number'),
            'type_choices': FeeRecord.TYPE_CHOICES,
            'status_choices': FeeRecord.STATUS_CHOICES,
        },
    )


@role_required(User.ROLE_STAFF)
def fee_detail_view(request, pk):
    fee_obj = get_object_or_404(
        FeeRecord.objects.select_related('student__user', 'created_by'),
        pk=pk,
    )
    student_fees = FeeRecord.objects.filter(student=fee_obj.student).exclude(pk=fee_obj.pk).order_by('-due_date')
    return render(
        request,
        'staff/fee_detail.html',
        {
            'page_title': f'Fee Details: {fee_obj.student.roll_number}',
            'fee_obj': fee_obj,
            'student_fees': student_fees,
        },
    )


@role_required(User.ROLE_STAFF)
@require_POST
def fee_delete_view(request, pk):
    fee_obj = get_object_or_404(FeeRecord, pk=pk)
    title = f'{fee_obj.student.roll_number} - {fee_obj.title}'
    fee_obj.delete()
    log_activity(
        request,
        action='Fee Record Deleted',
        module='Fees',
        description=f'Deleted fee record "{title}".',
    )
    messages.success(request, 'Fee record deleted.')
    return redirect('staff_fee_list')


# ------------------------------------------------------------------------------
# College Events & Event Registrations
# ------------------------------------------------------------------------------

@role_required(User.ROLE_STAFF)
def event_list_view(request):
    search = clean_str(request.GET, 'q')
    status_filter = clean_str(request.GET, 'status')

    qs = Event.objects.select_related('created_by').all()
    if status_filter == 'published':
        qs = qs.filter(is_published=True)
    elif status_filter == 'draft':
        qs = qs.filter(is_published=False)
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(venue__icontains=search)
        )

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'staff/event_list.html',
        {
            'page_title': 'College Events',
            'page_obj': page_obj,
            'search': search,
            'status_filter': status_filter,
        },
    )


def _save_event_from_post(request, event_obj=None):
    post = request.POST
    errors = {}
    form_data = {
        'title': clean_str(post, 'title'),
        'description': clean_str(post, 'description'),
        'event_date': clean_str(post, 'event_date'),
        'event_time': clean_str(post, 'event_time'),
        'venue': clean_str(post, 'venue', 'Main Auditorium'),
        'organizer': clean_str(post, 'organizer', 'College Connect'),
        'max_participants': clean_str(post, 'max_participants'),
        'is_published': post.get('is_published') == 'on',
    }

    if not form_data['title']:
        errors['title'] = 'Event title is required.'
    if not form_data['description']:
        errors['description'] = 'Event description is required.'
    parsed_date = parse_date(form_data['event_date'])
    if not parsed_date:
        errors['event_date'] = 'Enter a valid event date.'

    parsed_time = None
    if form_data['event_time']:
        parsed_time = parse_time(form_data['event_time'])
        if not parsed_time:
            errors['event_time'] = 'Enter a valid event time.'

    max_part = None
    if form_data['max_participants']:
        max_part = parse_positive_int(form_data['max_participants'], min_val=1)
        if max_part is None:
            errors['max_participants'] = 'Max participants must be a positive integer.'

    if errors:
        return None, form_data, errors

    obj = event_obj if event_obj else Event(created_by=request.user)
    obj.title = form_data['title']
    obj.description = form_data['description']
    obj.event_date = parsed_date
    obj.event_time = parsed_time
    obj.venue = form_data['venue'] or 'Main Auditorium'
    obj.organizer = form_data['organizer'] or 'College Connect'
    obj.max_participants = max_part
    obj.is_published = form_data['is_published']
    obj.save()
    return obj, form_data, {}


@role_required(User.ROLE_STAFF)
def event_create_view(request):
    form_data = {
        'title': '',
        'description': '',
        'event_date': '',
        'event_time': '10:00',
        'venue': 'Main Auditorium',
        'organizer': 'Student Affairs Committee',
        'max_participants': '',
        'is_published': False,
    }
    errors = {}

    if request.method == 'POST':
        event_obj, form_data, errors = _save_event_from_post(request)
        if event_obj:
            log_activity(
                request,
                action='Event Created',
                module='Events',
                description=f'Created event "{event_obj.title}" ({event_obj.event_date}).',
            )
            messages.success(request, f'Event "{event_obj.title}" created successfully.')
            return redirect('staff_event_detail', pk=event_obj.pk)

    return render(
        request,
        'staff/event_form.html',
        {'page_title': 'Create Event', 'is_edit': False, 'form_data': form_data, 'errors': errors},
    )


@role_required(User.ROLE_STAFF)
def event_edit_view(request, pk):
    event_obj = get_object_or_404(Event, pk=pk)
    form_data = {
        'title': event_obj.title,
        'description': event_obj.description,
        'event_date': event_obj.event_date.isoformat(),
        'event_time': event_obj.event_time.strftime('%H:%M') if event_obj.event_time else '',
        'venue': event_obj.venue,
        'organizer': event_obj.organizer,
        'max_participants': str(event_obj.max_participants) if event_obj.max_participants else '',
        'is_published': event_obj.is_published,
    }
    errors = {}

    if request.method == 'POST':
        updated, form_data, errors = _save_event_from_post(request, event_obj=event_obj)
        if updated:
            log_activity(
                request,
                action='Event Updated',
                module='Events',
                description=f'Updated event "{updated.title}".',
            )
            messages.success(request, f'Event "{updated.title}" updated successfully.')
            return redirect('staff_event_detail', pk=updated.pk)

    return render(
        request,
        'staff/event_form.html',
        {
            'page_title': f'Edit Event: {event_obj.title}',
            'is_edit': True,
            'event_obj': event_obj,
            'form_data': form_data,
            'errors': errors,
        },
    )


@role_required(User.ROLE_STAFF)
def event_detail_view(request, pk):
    event_obj = get_object_or_404(Event.objects.select_related('created_by'), pk=pk)
    recent_registrations = event_obj.registrations.select_related('student__user')[:5]
    reg_counts = {
        'total': event_obj.registrations.count(),
        'pending': event_obj.registrations.filter(status=EventRegistration.STATUS_PENDING).count(),
        'approved': event_obj.registrations.filter(status=EventRegistration.STATUS_APPROVED).count(),
        'rejected': event_obj.registrations.filter(status=EventRegistration.STATUS_REJECTED).count(),
    }
    return render(
        request,
        'staff/event_detail.html',
        {
            'page_title': event_obj.title,
            'event_obj': event_obj,
            'recent_registrations': recent_registrations,
            'reg_counts': reg_counts,
        },
    )


@role_required(User.ROLE_STAFF)
@require_POST
def event_toggle_publish_view(request, pk):
    event_obj = get_object_or_404(Event, pk=pk)
    event_obj.is_published = not event_obj.is_published
    event_obj.save(update_fields=['is_published', 'updated_at'])
    state = 'published' if event_obj.is_published else 'unpublished'
    log_activity(
        request,
        action=f'Event {state.title()}',
        module='Events',
        description=f'Event "{event_obj.title}" was {state}.',
    )
    messages.success(request, f'Event "{event_obj.title}" has been {state}.')
    return redirect('staff_event_detail', pk=event_obj.pk)


@role_required(User.ROLE_STAFF)
@require_POST
def event_delete_view(request, pk):
    event_obj = get_object_or_404(Event, pk=pk)
    title = event_obj.title
    event_obj.delete()
    log_activity(
        request,
        action='Event Deleted',
        module='Events',
        description=f'Deleted event "{title}".',
    )
    messages.success(request, f'Event "{title}" deleted.')
    return redirect('staff_event_list')


@role_required(User.ROLE_STAFF)
def event_registrations_view(request, pk):
    event_obj = get_object_or_404(Event, pk=pk)
    search = clean_str(request.GET, 'q')
    status_filter = clean_str(request.GET, 'status')

    qs = event_obj.registrations.select_related('student__user', 'reviewed_by').all()
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search:
        qs = qs.filter(
            Q(student__roll_number__icontains=search)
            | Q(student__user__first_name__icontains=search)
            | Q(student__user__last_name__icontains=search)
            | Q(student__department__icontains=search)
        )

    counts = {
        'total': event_obj.registrations.count(),
        'pending': event_obj.registrations.filter(status=EventRegistration.STATUS_PENDING).count(),
        'approved': event_obj.registrations.filter(status=EventRegistration.STATUS_APPROVED).count(),
        'rejected': event_obj.registrations.filter(status=EventRegistration.STATUS_REJECTED).count(),
    }
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'staff/event_registrations.html',
        {
            'page_title': f'Registrations: {event_obj.title}',
            'event_obj': event_obj,
            'page_obj': page_obj,
            'search': search,
            'status_filter': status_filter,
            'status_choices': EventRegistration.STATUS_CHOICES,
            'counts': counts,
        },
    )


@role_required(User.ROLE_STAFF)
@require_POST
def registration_status_ajax(request, event_pk, reg_pk):
    """AJAX endpoint for Staff to approve or reject a student event registration."""
    event_obj = get_object_or_404(Event, pk=event_pk)
    reg = get_object_or_404(EventRegistration, pk=reg_pk, event=event_obj)

    try:
        payload = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except (json.JSONDecodeError, ValueError):
        payload = request.POST

    action_status = (payload.get('status') or '').strip()
    if action_status not in (EventRegistration.STATUS_APPROVED, EventRegistration.STATUS_REJECTED):
        return JsonResponse({'success': False, 'error': 'Invalid registration status.'}, status=400)

    reg.status = action_status
    reg.reviewed_by = request.user
    reg.reviewed_at = timezone.now()
    if 'remarks' in payload:
        reg.remarks = str(payload.get('remarks') or '').strip()
    reg.save()

    log_activity(
        request,
        action=f'Registration {reg.get_status_display()}',
        module='Events',
        description=f'{reg.student.roll_number} registration for "{event_obj.title}" marked {reg.get_status_display()}.',
    )

    counts = {
        'total': event_obj.registrations.count(),
        'pending': event_obj.registrations.filter(status=EventRegistration.STATUS_PENDING).count(),
        'approved': event_obj.registrations.filter(status=EventRegistration.STATUS_APPROVED).count(),
        'rejected': event_obj.registrations.filter(status=EventRegistration.STATUS_REJECTED).count(),
    }

    return JsonResponse({
        'success': True,
        'reg_id': reg.pk,
        'status': reg.status,
        'status_display': reg.get_status_display(),
        'badge_class': reg.status_badge_class,
        'counts': counts,
        'message': f'{reg.student.user.display_name} marked as {reg.get_status_display()}.',
    })


# ------------------------------------------------------------------------------
# Library Books & Reviews
# ------------------------------------------------------------------------------

@role_required(User.ROLE_STAFF)
def book_list_view(request):
    search = clean_str(request.GET, 'q')
    avail_filter = clean_str(request.GET, 'availability')

    qs = Book.objects.annotate(avg_rating=Avg('reviews__rating')).order_by('title')
    if avail_filter == 'available':
        qs = qs.filter(is_available=True)
    elif avail_filter == 'unavailable':
        qs = qs.filter(is_available=False)
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(author__icontains=search)
            | Q(isbn__icontains=search)
            | Q(category__icontains=search)
        )

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'staff/book_list.html',
        {
            'page_title': 'Library Books',
            'page_obj': page_obj,
            'search': search,
            'avail_filter': avail_filter,
        },
    )


def _save_book_from_post(request, book_obj=None):
    post = request.POST
    errors = {}
    form_data = {
        'title': clean_str(post, 'title'),
        'author': clean_str(post, 'author'),
        'isbn': clean_str(post, 'isbn'),
        'category': clean_str(post, 'category', 'General'),
        'publisher': clean_str(post, 'publisher'),
        'total_copies': clean_str(post, 'total_copies', '1'),
        'available_copies': clean_str(post, 'available_copies', '1'),
        'shelf_location': clean_str(post, 'shelf_location'),
        'description': clean_str(post, 'description'),
        'is_available': post.get('is_available') == 'on',
    }

    if not form_data['title']:
        errors['title'] = 'Book title is required.'
    if not form_data['author']:
        errors['author'] = 'Author name is required.'

    if form_data['isbn']:
        isbn_qs = Book.objects.filter(isbn__iexact=form_data['isbn'])
        if book_obj:
            isbn_qs = isbn_qs.exclude(pk=book_obj.pk)
        if isbn_qs.exists():
            errors['isbn'] = 'A book with this ISBN already exists.'

    total_copies = parse_positive_int(form_data['total_copies'], min_val=1)
    if total_copies is None:
        errors['total_copies'] = 'Total copies must be at least 1.'

    available_copies = parse_positive_int(form_data['available_copies'], min_val=0)
    if available_copies is None:
        errors['available_copies'] = 'Available copies must be 0 or greater.'
    elif total_copies is not None and available_copies > total_copies:
        errors['available_copies'] = 'Available copies cannot exceed total copies.'

    if errors:
        return None, form_data, errors

    obj = book_obj if book_obj else Book(added_by=request.user)
    obj.title = form_data['title']
    obj.author = form_data['author']
    obj.isbn = form_data['isbn'] or None
    obj.category = form_data['category'] or 'General'
    obj.publisher = form_data['publisher']
    obj.total_copies = total_copies
    obj.available_copies = available_copies
    obj.shelf_location = form_data['shelf_location']
    obj.description = form_data['description']
    obj.is_available = form_data['is_available'] and available_copies > 0
    obj.save()
    return obj, form_data, {}


@role_required(User.ROLE_STAFF)
def book_create_view(request):
    form_data = {
        'title': '',
        'author': '',
        'isbn': '',
        'category': 'Computer Science',
        'publisher': '',
        'total_copies': '5',
        'available_copies': '5',
        'shelf_location': '',
        'description': '',
        'is_available': True,
    }
    errors = {}

    if request.method == 'POST':
        book_obj, form_data, errors = _save_book_from_post(request)
        if book_obj:
            log_activity(
                request,
                action='Book Added',
                module='Library',
                description=f'Added book "{book_obj.title}" by {book_obj.author}.',
            )
            messages.success(request, f'Book "{book_obj.title}" added to the library.')
            return redirect('staff_book_detail', pk=book_obj.pk)

    return render(
        request,
        'staff/book_form.html',
        {'page_title': 'Add Library Book', 'is_edit': False, 'form_data': form_data, 'errors': errors},
    )


@role_required(User.ROLE_STAFF)
def book_edit_view(request, pk):
    book_obj = get_object_or_404(Book, pk=pk)
    form_data = {
        'title': book_obj.title,
        'author': book_obj.author,
        'isbn': book_obj.isbn or '',
        'category': book_obj.category,
        'publisher': book_obj.publisher,
        'total_copies': str(book_obj.total_copies),
        'available_copies': str(book_obj.available_copies),
        'shelf_location': book_obj.shelf_location,
        'description': book_obj.description,
        'is_available': book_obj.is_available,
    }
    errors = {}

    if request.method == 'POST':
        updated, form_data, errors = _save_book_from_post(request, book_obj=book_obj)
        if updated:
            log_activity(
                request,
                action='Book Updated',
                module='Library',
                description=f'Updated book "{updated.title}".',
            )
            messages.success(request, f'Book "{updated.title}" updated successfully.')
            return redirect('staff_book_detail', pk=updated.pk)

    return render(
        request,
        'staff/book_form.html',
        {
            'page_title': f'Edit Book: {book_obj.title}',
            'is_edit': True,
            'book_obj': book_obj,
            'form_data': form_data,
            'errors': errors,
        },
    )


@role_required(User.ROLE_STAFF)
def book_detail_view(request, pk):
    book_obj = get_object_or_404(Book.objects.select_related('added_by'), pk=pk)
    reviews = book_obj.reviews.select_related('student__user').all()
    page_obj = paginate_queryset(request, reviews, per_page=10)
    return render(
        request,
        'staff/book_detail.html',
        {
            'page_title': book_obj.title,
            'book_obj': book_obj,
            'page_obj': page_obj,
            'review_count': reviews.count(),
        },
    )


@role_required(User.ROLE_STAFF)
@require_POST
def book_delete_view(request, pk):
    book_obj = get_object_or_404(Book, pk=pk)
    title = book_obj.title
    book_obj.delete()
    log_activity(
        request,
        action='Book Deleted',
        module='Library',
        description=f'Deleted book "{title}".',
    )
    messages.success(request, f'Book "{title}" deleted from the library.')
    return redirect('staff_book_list')
