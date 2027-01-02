"""
Admin (Role 1) views for College Connect - Stage 1.

Covers:
- Admin dashboard (role counts, active/inactive users, pending maintenance, recent activity)
- User management for all 6 roles (list with AJAX search & role filter, add, edit, view, delete)
- Parent-to-student linking (inside user add/edit + quick link form on user detail)
- AJAX activate / deactivate user
- Roles and permissions management (using Django Groups & Permissions)
- System activity log with AJAX search & module filter
- Maintenance requests list & detail with AJAX status updates

No forms.py is used — validation is implemented directly in this module.
"""

import json
from django.contrib import messages
from django.contrib.auth.models import Permission
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import (
    clean_str,
    ensure_role_groups,
    is_ajax,
    is_valid_email,
    log_activity,
    paginate_queryset,
    parse_date,
    parse_positive_int,
    role_required,
    sync_user_role_group,
)
from .models import (
    ActivityLog,
    MaintenanceRequest,
    StaffProfile,
    StudentProfile,
    TeacherProfile,
    User,
)
from college_users.models import Exam, Subject


def _get_user_stats():
    counts_by_role = {
        row['role']: row['total']
        for row in User.objects.values('role').annotate(total=Count('id'))
    }
    return {
        'total': User.objects.count(),
        'active': User.objects.filter(is_active=True).count(),
        'inactive': User.objects.filter(is_active=False).count(),
        'role_counts': [
            {'id': r_id, 'name': r_name, 'count': counts_by_role.get(r_id, 0)}
            for r_id, r_name in User.ROLE_CHOICES
        ],
    }


@role_required(User.ROLE_ADMIN)
def dashboard_view(request):
    stats = _get_user_stats()
    pending_maintenance = MaintenanceRequest.objects.filter(
        status=MaintenanceRequest.STATUS_PENDING
    ).count()
    in_progress_maintenance = MaintenanceRequest.objects.filter(
        status=MaintenanceRequest.STATUS_IN_PROGRESS
    ).count()
    recent_maintenance = MaintenanceRequest.objects.select_related('submitted_by')[:5]
    recent_activity = ActivityLog.objects.select_related('user')[:8]

    return render(
        request,
        'admin_panel/dashboard.html',
        {
            'page_title': 'Admin Dashboard',
            'stats': stats,
            'pending_maintenance': pending_maintenance,
            'in_progress_maintenance': in_progress_maintenance,
            'recent_maintenance': recent_maintenance,
            'recent_activity': recent_activity,
        },
    )


@role_required(User.ROLE_ADMIN)
def user_list_view(request):
    search = clean_str(request.GET, 'q')
    role_filter = clean_str(request.GET, 'role')
    status_filter = clean_str(request.GET, 'status')

    qs = User.objects.select_related(
        'student_profile',
        'teacher_profile',
        'staff_profile',
    ).all()

    if role_filter and role_filter.isdigit():
        qs = qs.filter(role=int(role_filter))

    if status_filter == 'active':
        qs = qs.filter(is_active=True)
    elif status_filter == 'inactive':
        qs = qs.filter(is_active=False)

    if search:
        qs = qs.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(phone__icontains=search)
            | Q(student_profile__roll_number__icontains=search)
            | Q(teacher_profile__employee_id__icontains=search)
            | Q(staff_profile__employee_id__icontains=search)
        )

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'admin_panel/user_list.html',
        {
            'page_title': 'User Management',
            'page_obj': page_obj,
            'search': search,
            'role_filter': role_filter,
            'status_filter': status_filter,
            'role_choices': User.ROLE_CHOICES,
            'stats': _get_user_stats(),
        },
    )


def _extract_user_form_data(user=None):
    data = {
        'username': user.username if user else '',
        'first_name': user.first_name if user else '',
        'last_name': user.last_name if user else '',
        'email': user.email if user else '',
        'phone': user.phone if user else '',
        'address': user.address if user else '',
        'role': str(user.role) if user else str(User.ROLE_STUDENT),
        'is_active': user.is_active if user else True,
        'roll_number': '',
        'department': '',
        'semester': '1',
        'batch': '',
        'date_of_birth': '',
        'guardian_phone': '',
        'employee_id': '',
        'designation': '',
        'qualification': '',
        'joining_date': '',
        'parent_ids': [],
        'student_ids': [],
    }
    if user:
        if user.role == User.ROLE_STUDENT and hasattr(user, 'student_profile'):
            sp = user.student_profile
            data.update({
                'roll_number': sp.roll_number,
                'department': sp.department,
                'semester': str(sp.semester),
                'batch': sp.batch,
                'date_of_birth': sp.date_of_birth.isoformat() if sp.date_of_birth else '',
                'guardian_phone': sp.guardian_phone,
                'parent_ids': list(sp.parents.values_list('id', flat=True)),
            })
        elif user.role == User.ROLE_TEACHER and hasattr(user, 'teacher_profile'):
            tp = user.teacher_profile
            data.update({
                'employee_id': tp.employee_id,
                'department': tp.department,
                'designation': tp.designation,
                'qualification': tp.qualification,
                'joining_date': tp.joining_date.isoformat() if tp.joining_date else '',
            })
        elif user.role == User.ROLE_STAFF and hasattr(user, 'staff_profile'):
            st = user.staff_profile
            data.update({
                'employee_id': st.employee_id,
                'department': st.department,
                'designation': st.designation,
                'joining_date': st.joining_date.isoformat() if st.joining_date else '',
            })
        elif user.role == User.ROLE_PARENT:
            data['student_ids'] = list(user.children_profiles.values_list('id', flat=True))
    return data


def _save_user_from_post(request, target_user=None):
    is_edit = target_user is not None
    errors = {}
    post = request.POST

    role_val = parse_positive_int(post.get('role'), min_val=1)
    valid_role_ids = [r[0] for r in User.ROLE_CHOICES]

    form_data = {
        'username': clean_str(post, 'username'),
        'first_name': clean_str(post, 'first_name'),
        'last_name': clean_str(post, 'last_name'),
        'email': clean_str(post, 'email'),
        'phone': clean_str(post, 'phone'),
        'address': clean_str(post, 'address'),
        'role': str(role_val) if role_val else '',
        'is_active': post.get('is_active') == 'on',
        'roll_number': clean_str(post, 'roll_number'),
        'department': clean_str(post, 'department'),
        'semester': clean_str(post, 'semester', '1'),
        'batch': clean_str(post, 'batch'),
        'date_of_birth': clean_str(post, 'date_of_birth'),
        'guardian_phone': clean_str(post, 'guardian_phone'),
        'employee_id': clean_str(post, 'employee_id'),
        'designation': clean_str(post, 'designation'),
        'qualification': clean_str(post, 'qualification'),
        'joining_date': clean_str(post, 'joining_date'),
        'parent_ids': [int(x) for x in post.getlist('parent_ids') if x.isdigit()],
        'student_ids': [int(x) for x in post.getlist('student_ids') if x.isdigit()],
    }

    password = post.get('password', '')
    confirm_password = post.get('confirm_password', '')

    # Core field validation
    if not form_data['username']:
        errors['username'] = 'Username is required.'
    elif ' ' in form_data['username']:
        errors['username'] = 'Username cannot contain spaces.'
    else:
        u_qs = User.objects.filter(username__iexact=form_data['username'])
        if is_edit:
            u_qs = u_qs.exclude(pk=target_user.pk)
        if u_qs.exists():
            errors['username'] = 'This username is already taken.'

    if not form_data['first_name']:
        errors['first_name'] = 'First name is required.'

    if not form_data['email']:
        errors['email'] = 'Email address is required.'
    elif not is_valid_email(form_data['email']):
        errors['email'] = 'Enter a valid email address.'
    else:
        e_qs = User.objects.filter(email__iexact=form_data['email'])
        if is_edit:
            e_qs = e_qs.exclude(pk=target_user.pk)
        existing_email_user = e_qs.first()
        if existing_email_user is not None:
            errors['email'] = (
                f'This email address is already registered to '
                f'"{existing_email_user.username}" ({existing_email_user.get_role_display()}).'
            )

    if role_val not in valid_role_ids:
        errors['role'] = 'Please select a valid role.'

    # Password validation (required on create, optional on edit)
    if not is_edit or password:
        if not password:
            errors['password'] = 'Password is required for a new user.'
        else:
            try:
                validate_password(password)
            except ValidationError as exc:
                errors['password'] = ' '.join(exc.messages)
        if password and confirm_password != password:
            errors['confirm_password'] = 'Passwords do not match.'

    # Role-specific validation
    dob = None
    join_date = None
    semester_num = 1

    if role_val == User.ROLE_STUDENT:
        if not form_data['roll_number']:
            errors['roll_number'] = 'Roll number is required for students.'
        else:
            rn_qs = StudentProfile.objects.filter(roll_number__iexact=form_data['roll_number'])
            if is_edit and hasattr(target_user, 'student_profile'):
                rn_qs = rn_qs.exclude(pk=target_user.student_profile.pk)
            if rn_qs.exists():
                errors['roll_number'] = 'This roll number already exists.'
        if not form_data['department']:
            errors['department'] = 'Department is required for students.'
        semester_num = parse_positive_int(form_data['semester'], min_val=1)
        if semester_num is None or semester_num > 12:
            errors['semester'] = 'Semester must be a number between 1 and 12.'
        if form_data['date_of_birth']:
            dob = parse_date(form_data['date_of_birth'])
            if dob is None:
                errors['date_of_birth'] = 'Enter a valid date (YYYY-MM-DD).'

    elif role_val == User.ROLE_TEACHER:
        if not form_data['employee_id']:
            errors['employee_id'] = 'Employee ID is required for teachers.'
        else:
            emp_qs = TeacherProfile.objects.filter(employee_id__iexact=form_data['employee_id'])
            if is_edit and hasattr(target_user, 'teacher_profile'):
                emp_qs = emp_qs.exclude(pk=target_user.teacher_profile.pk)
            if emp_qs.exists():
                errors['employee_id'] = 'This employee ID already exists.'
        if not form_data['department']:
            errors['department'] = 'Department is required for teachers.'
        if form_data['joining_date']:
            join_date = parse_date(form_data['joining_date'])
            if join_date is None:
                errors['joining_date'] = 'Enter a valid date (YYYY-MM-DD).'

    elif role_val == User.ROLE_STAFF:
        if not form_data['employee_id']:
            errors['employee_id'] = 'Employee ID is required for staff.'
        else:
            emp_qs = StaffProfile.objects.filter(employee_id__iexact=form_data['employee_id'])
            if is_edit and hasattr(target_user, 'staff_profile'):
                emp_qs = emp_qs.exclude(pk=target_user.staff_profile.pk)
            if emp_qs.exists():
                errors['employee_id'] = 'This employee ID already exists.'
        if not form_data['department']:
            errors['department'] = 'Department is required for staff.'
        if form_data['joining_date']:
            join_date = parse_date(form_data['joining_date'])
            if join_date is None:
                errors['joining_date'] = 'Enter a valid date (YYYY-MM-DD).'

    # Prevent admin from deactivating themselves
    if is_edit and target_user.pk == request.user.pk and not form_data['is_active']:
        errors['is_active'] = 'You cannot deactivate your own account.'

    if errors:
        return None, form_data, errors

    user = target_user if is_edit else User()
    user.username = form_data['username']
    user.first_name = form_data['first_name']
    user.last_name = form_data['last_name']
    user.email = form_data['email']
    user.phone = form_data['phone']
    user.address = form_data['address']
    user.role = role_val
    user.is_active = form_data['is_active']
    if password:
        user.set_password(password)
    user.save()
    sync_user_role_group(user)

    # Save/update role-specific profile
    if role_val == User.ROLE_STUDENT:
        profile, _ = StudentProfile.objects.update_or_create(
            user=user,
            defaults={
                'roll_number': form_data['roll_number'],
                'department': form_data['department'],
                'semester': semester_num,
                'batch': form_data['batch'],
                'date_of_birth': dob,
                'guardian_phone': form_data['guardian_phone'],
            },
        )
        parents = User.objects.filter(pk__in=form_data['parent_ids'], role=User.ROLE_PARENT)
        profile.parents.set(parents)
    elif role_val == User.ROLE_TEACHER:
        TeacherProfile.objects.update_or_create(
            user=user,
            defaults={
                'employee_id': form_data['employee_id'],
                'department': form_data['department'],
                'designation': form_data['designation'] or 'Assistant Professor',
                'qualification': form_data['qualification'],
                'joining_date': join_date,
            },
        )
    elif role_val == User.ROLE_STAFF:
        StaffProfile.objects.update_or_create(
            user=user,
            defaults={
                'employee_id': form_data['employee_id'],
                'department': form_data['department'],
                'designation': form_data['designation'] or 'Office Staff',
                'joining_date': join_date,
            },
        )
    elif role_val == User.ROLE_PARENT:
        linked_students = StudentProfile.objects.filter(pk__in=form_data['student_ids'])
        user.children_profiles.set(linked_students)

    return user, form_data, {}


@role_required(User.ROLE_ADMIN)
def user_create_view(request):
    form_data = _extract_user_form_data()
    errors = {}

    if request.method == 'POST':
        user, form_data, errors = _save_user_from_post(request)
        if user:
            log_activity(
                request,
                action='User Created',
                module='Users',
                description=f'Created {user.get_role_display()} account "{user.username}".',
            )
            messages.success(request, f'User "{user.display_name}" created successfully.')
            return redirect('admin_user_detail', pk=user.pk)

    return render(
        request,
        'admin_panel/user_form.html',
        {
            'page_title': 'Add New User',
            'is_edit': False,
            'form_data': form_data,
            'errors': errors,
            'role_choices': User.ROLE_CHOICES,
            'all_parents': User.objects.filter(role=User.ROLE_PARENT).order_by('first_name', 'username'),
            'all_students': StudentProfile.objects.select_related('user').order_by('roll_number'),
        },
    )


@role_required(User.ROLE_ADMIN)
def user_edit_view(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    form_data = _extract_user_form_data(target_user)
    errors = {}

    if request.method == 'POST':
        updated_user, form_data, errors = _save_user_from_post(request, target_user=target_user)
        if updated_user:
            log_activity(
                request,
                action='User Updated',
                module='Users',
                description=f'Updated {updated_user.get_role_display()} account "{updated_user.username}".',
            )
            messages.success(request, f'User "{updated_user.display_name}" updated successfully.')
            return redirect('admin_user_detail', pk=updated_user.pk)

    return render(
        request,
        'admin_panel/user_form.html',
        {
            'page_title': f'Edit User: {target_user.display_name}',
            'is_edit': True,
            'target_user': target_user,
            'form_data': form_data,
            'errors': errors,
            'role_choices': User.ROLE_CHOICES,
            'all_parents': User.objects.filter(role=User.ROLE_PARENT).order_by('first_name', 'username'),
            'all_students': StudentProfile.objects.select_related('user').order_by('roll_number'),
        },
    )


@role_required(User.ROLE_ADMIN)
def user_detail_view(request, pk):
    target_user = get_object_or_404(
        User.objects.select_related('student_profile', 'teacher_profile', 'staff_profile'),
        pk=pk,
    )

    # Allow Admin to link/unlink students directly on a Parent detail page
    if request.method == 'POST' and target_user.role == User.ROLE_PARENT:
        student_ids = [int(x) for x in request.POST.getlist('student_ids') if x.isdigit()]
        linked = StudentProfile.objects.filter(pk__in=student_ids)
        target_user.children_profiles.set(linked)
        log_activity(
            request,
            action='Parent Linked',
            module='Users',
            description=f'Updated linked students for parent "{target_user.username}" ({linked.count()} linked).',
        )
        messages.success(request, 'Linked students updated successfully.')
        return redirect('admin_user_detail', pk=target_user.pk)

    # Allow Admin to link/unlink parents directly on a Student detail page
    if request.method == 'POST' and target_user.role == User.ROLE_STUDENT and hasattr(target_user, 'student_profile'):
        parent_ids = [int(x) for x in request.POST.getlist('parent_ids') if x.isdigit()]
        parents = User.objects.filter(pk__in=parent_ids, role=User.ROLE_PARENT)
        target_user.student_profile.parents.set(parents)
        log_activity(
            request,
            action='Student Parents Linked',
            module='Users',
            description=f'Updated linked parents for student "{target_user.username}" ({parents.count()} linked).',
        )
        messages.success(request, 'Linked parents updated successfully.')
        return redirect('admin_user_detail', pk=target_user.pk)

    recent_logs = ActivityLog.objects.filter(user=target_user)[:10]
    all_students = StudentProfile.objects.select_related('user').order_by('roll_number')
    all_parents = User.objects.filter(role=User.ROLE_PARENT).order_by('first_name', 'username')

    return render(
        request,
        'admin_panel/user_detail.html',
        {
            'page_title': f'User Details: {target_user.display_name}',
            'target_user': target_user,
            'recent_logs': recent_logs,
            'all_students': all_students,
            'all_parents': all_parents,
            'linked_student_ids': (
                list(target_user.children_profiles.values_list('id', flat=True))
                if target_user.role == User.ROLE_PARENT else []
            ),
            'linked_parent_ids': (
                list(target_user.student_profile.parents.values_list('id', flat=True))
                if target_user.role == User.ROLE_STUDENT and hasattr(target_user, 'student_profile') else []
            ),
        },
    )


@role_required(User.ROLE_ADMIN)
@require_POST
def user_delete_view(request, pk):
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk:
        messages.error(request, 'You cannot delete your own account.')
        return redirect('admin_user_list')
    username = target_user.username
    role_name = target_user.get_role_display()
    target_user.delete()
    log_activity(
        request,
        action='User Deleted',
        module='Users',
        description=f'Deleted {role_name} account "{username}".',
    )
    messages.success(request, f'User "{username}" has been deleted.')
    return redirect('admin_user_list')


@role_required(User.ROLE_ADMIN)
@require_POST
def user_toggle_active_ajax(request, pk):
    """AJAX endpoint to activate or deactivate a user account."""
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk:
        return JsonResponse(
            {'success': False, 'error': 'You cannot deactivate your own account.'},
            status=400,
        )

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=['is_active', 'updated_at'])

    state_label = 'activated' if target_user.is_active else 'deactivated'
    log_activity(
        request,
        action=f'User {state_label.title()}',
        module='Users',
        description=f'Admin {state_label} account "{target_user.username}".',
    )

    stats = _get_user_stats()
    return JsonResponse({
        'success': True,
        'user_id': target_user.pk,
        'is_active': target_user.is_active,
        'status_label': 'Active' if target_user.is_active else 'Inactive',
        'message': f'User "{target_user.display_name}" has been {state_label}.',
        'active_count': stats['active'],
        'inactive_count': stats['inactive'],
    })


@role_required(User.ROLE_ADMIN)
def role_permissions_view(request):
    """Manage Django Groups and Permissions mapped to each of the 6 College Connect roles."""
    groups = ensure_role_groups()
    selected_role_param = clean_str(request.GET, 'role', str(User.ROLE_STAFF))
    selected_role = int(selected_role_param) if selected_role_param.isdigit() else User.ROLE_STAFF
    if selected_role not in groups:
        selected_role = User.ROLE_STAFF

    if request.method == 'POST':
        post_role = parse_positive_int(request.POST.get('role'), min_val=1)
        if post_role in groups:
            perm_ids = [int(pid) for pid in request.POST.getlist('permissions') if pid.isdigit()]
            valid_perms = Permission.objects.filter(
                pk__in=perm_ids,
                content_type__app_label='college_admin',
            )
            groups[post_role].permissions.set(valid_perms)
            role_label = dict(User.ROLE_CHOICES).get(post_role, f'Role {post_role}')
            log_activity(
                request,
                action='Permissions Updated',
                module='Roles',
                description=f'Updated permissions for {role_label} ({valid_perms.count()} assigned).',
            )
            messages.success(request, f'Permissions for {role_label} saved successfully.')
            return redirect(f'{request.path}?role={post_role}')

    app_permissions = Permission.objects.filter(
        content_type__app_label='college_admin'
    ).select_related('content_type').order_by('content_type__model', 'codename')

    grouped_permissions = {}
    for perm in app_permissions:
        model_label = perm.content_type.name.title()
        grouped_permissions.setdefault(model_label, []).append(perm)

    selected_group = groups[selected_role]
    assigned_ids = set(selected_group.permissions.values_list('id', flat=True))

    role_summaries = []
    for role_id, role_name in User.ROLE_CHOICES:
        grp = groups[role_id]
        role_summaries.append({
            'id': role_id,
            'name': role_name,
            'platform': 'Django Web (Stage 1)' if role_id in User.WEB_ROLES else 'Flutter API (Stage 2)',
            'user_count': User.objects.filter(role=role_id).count(),
            'perm_count': grp.permissions.count(),
        })

    return render(
        request,
        'admin_panel/role_permissions.html',
        {
            'page_title': 'Roles & Permissions',
            'role_summaries': role_summaries,
            'selected_role': selected_role,
            'selected_role_name': dict(User.ROLE_CHOICES).get(selected_role),
            'grouped_permissions': grouped_permissions,
            'assigned_ids': assigned_ids,
        },
    )


@role_required(User.ROLE_ADMIN)
def activity_log_view(request):
    search = clean_str(request.GET, 'q')
    module_filter = clean_str(request.GET, 'module')

    qs = ActivityLog.objects.select_related('user').all()
    if module_filter:
        qs = qs.filter(module__iexact=module_filter)
    if search:
        qs = qs.filter(
            Q(action__icontains=search)
            | Q(description__icontains=search)
            | Q(module__icontains=search)
            | Q(user__username__icontains=search)
            | Q(user__first_name__icontains=search)
            | Q(user__last_name__icontains=search)
        )

    modules = (
        ActivityLog.objects.order_by('module')
        .values_list('module', flat=True)
        .distinct()
    )
    page_obj = paginate_queryset(request, qs, per_page=15)

    return render(
        request,
        'admin_panel/activity_log.html',
        {
            'page_title': 'System Activity Log',
            'page_obj': page_obj,
            'search': search,
            'module_filter': module_filter,
            'modules': modules,
        },
    )


@role_required(User.ROLE_ADMIN)
def maintenance_list_view(request):
    search = clean_str(request.GET, 'q')
    status_filter = clean_str(request.GET, 'status')
    priority_filter = clean_str(request.GET, 'priority')

    qs = MaintenanceRequest.objects.select_related('submitted_by', 'assigned_to').all()
    if status_filter:
        qs = qs.filter(status=status_filter)
    if priority_filter:
        qs = qs.filter(priority=priority_filter)
    if search:
        qs = qs.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(location__icontains=search)
            | Q(submitted_by__username__icontains=search)
            | Q(submitted_by__first_name__icontains=search)
        )

    counts = {
        'all': MaintenanceRequest.objects.count(),
        'pending': MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_PENDING).count(),
        'in_progress': MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_IN_PROGRESS).count(),
        'resolved': MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_RESOLVED).count(),
    }

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'admin_panel/maintenance_list.html',
        {
            'page_title': 'Maintenance Requests',
            'page_obj': page_obj,
            'search': search,
            'status_filter': status_filter,
            'priority_filter': priority_filter,
            'status_choices': MaintenanceRequest.STATUS_CHOICES,
            'priority_choices': MaintenanceRequest.PRIORITY_CHOICES,
            'counts': counts,
        },
    )


@role_required(User.ROLE_ADMIN)
def maintenance_detail_view(request, pk):
    req_obj = get_object_or_404(
        MaintenanceRequest.objects.select_related('submitted_by', 'assigned_to'),
        pk=pk,
    )

    if request.method == 'POST':
        new_status = clean_str(request.POST, 'status')
        remarks = clean_str(request.POST, 'admin_remarks')
        valid_statuses = [c[0] for c in MaintenanceRequest.STATUS_CHOICES]

        if new_status not in valid_statuses:
            messages.error(request, 'Please select a valid maintenance status.')
        else:
            req_obj.status = new_status
            req_obj.admin_remarks = remarks
            req_obj.assigned_to = request.user
            req_obj.save()
            log_activity(
                request,
                action='Maintenance Status Updated',
                module='Maintenance',
                description=f'Request #{req_obj.pk} updated to {req_obj.get_status_display()}.',
            )
            messages.success(request, f'Request #{req_obj.pk} status updated to {req_obj.get_status_display()}.')
            return redirect('admin_maintenance_detail', pk=req_obj.pk)

    return render(
        request,
        'admin_panel/maintenance_detail.html',
        {
            'page_title': f'Maintenance Request #{req_obj.pk}',
            'req_obj': req_obj,
            'status_choices': MaintenanceRequest.STATUS_CHOICES,
        },
    )


@role_required(User.ROLE_ADMIN)
@require_POST
def maintenance_status_ajax(request, pk):
    """AJAX endpoint for Admin to update maintenance request status."""
    req_obj = get_object_or_404(MaintenanceRequest, pk=pk)

    try:
        payload = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except (json.JSONDecodeError, ValueError):
        payload = request.POST

    new_status = (payload.get('status') or '').strip()
    admin_remarks = payload.get('admin_remarks')

    valid_statuses = [c[0] for c in MaintenanceRequest.STATUS_CHOICES]
    if new_status not in valid_statuses:
        return JsonResponse({'success': False, 'error': 'Invalid status value.'}, status=400)

    req_obj.status = new_status
    if admin_remarks is not None:
        req_obj.admin_remarks = str(admin_remarks).strip()
    req_obj.assigned_to = request.user
    req_obj.save()

    log_activity(
        request,
        action='Maintenance Status Updated',
        module='Maintenance',
        description=f'Request #{req_obj.pk} ("{req_obj.title}") updated to {req_obj.get_status_display()} via AJAX.',
    )

    counts = {
        'all': MaintenanceRequest.objects.count(),
        'pending': MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_PENDING).count(),
        'in_progress': MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_IN_PROGRESS).count(),
        'resolved': MaintenanceRequest.objects.filter(status=MaintenanceRequest.STATUS_RESOLVED).count(),
    }

    return JsonResponse({
        'success': True,
        'request_id': req_obj.pk,
        'status': req_obj.status,
        'status_display': req_obj.get_status_display(),
        'badge_class': req_obj.status_badge_class,
        'updated_at': req_obj.updated_at.strftime('%d %b %Y, %I:%M %p'),
        'counts': counts,
        'message': f'Request #{req_obj.pk} marked as {req_obj.get_status_display()}.',
    })


# ------------------------------------------------------------------------------
# Subject Management (assign subjects to teachers — no forms.py)
# ------------------------------------------------------------------------------

@role_required(User.ROLE_ADMIN)
def subject_list_view(request):
    search = clean_str(request.GET, 'q')
    teacher_filter = clean_str(request.GET, 'teacher')

    qs = Subject.objects.select_related('teacher__user').all()
    if teacher_filter == 'unassigned':
        qs = qs.filter(teacher__isnull=True)
    elif teacher_filter.isdigit():
        qs = qs.filter(teacher_id=int(teacher_filter))

    if search:
        qs = qs.filter(
            Q(name__icontains=search)
            | Q(code__icontains=search)
            | Q(teacher__user__first_name__icontains=search)
            | Q(teacher__user__last_name__icontains=search)
            | Q(teacher__employee_id__icontains=search)
        )

    teachers = TeacherProfile.objects.select_related('user').order_by('user__first_name', 'employee_id')
    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'admin_panel/subject_list.html',
        {
            'page_title': 'Subjects & Teacher Assignment',
            'page_obj': page_obj,
            'search': search,
            'teacher_filter': teacher_filter,
            'teachers': teachers,
        },
    )


def _save_subject_from_post(request, subject_obj=None):
    post = request.POST
    errors = {}
    form_data = {
        'name': clean_str(post, 'name'),
        'code': clean_str(post, 'code').upper(),
        'teacher': clean_str(post, 'teacher'),
    }

    if not form_data['name']:
        errors['name'] = 'Subject name is required.'
    if not form_data['code']:
        errors['code'] = 'Subject code is required.'
    else:
        code_qs = Subject.objects.filter(code__iexact=form_data['code'])
        if subject_obj:
            code_qs = code_qs.exclude(pk=subject_obj.pk)
        if code_qs.exists():
            errors['code'] = 'A subject with this code already exists.'

    teacher = None
    if form_data['teacher']:
        if not form_data['teacher'].isdigit():
            errors['teacher'] = 'Select a valid teacher.'
        else:
            teacher = TeacherProfile.objects.filter(pk=int(form_data['teacher'])).first()
            if teacher is None:
                errors['teacher'] = 'Selected teacher was not found.'

    if errors:
        return None, form_data, errors

    obj = subject_obj if subject_obj else Subject()
    obj.name = form_data['name']
    obj.code = form_data['code']
    obj.teacher = teacher
    obj.save()
    return obj, form_data, {}


@role_required(User.ROLE_ADMIN)
def subject_create_view(request):
    form_data = {'name': '', 'code': '', 'teacher': ''}
    errors = {}

    if request.method == 'POST':
        subject_obj, form_data, errors = _save_subject_from_post(request)
        if subject_obj:
            assigned_label = subject_obj.teacher.user.display_name if subject_obj.teacher else 'Unassigned'
            log_activity(
                request,
                action='Subject Created',
                module='Subjects',
                description=f'Created subject "{subject_obj.code} - {subject_obj.name}" (Teacher: {assigned_label}).',
            )
            messages.success(request, f'Subject "{subject_obj.code} - {subject_obj.name}" added successfully.')
            return redirect('admin_subject_list')

    teachers = TeacherProfile.objects.select_related('user').order_by('user__first_name', 'employee_id')
    return render(
        request,
        'admin_panel/subject_form.html',
        {
            'page_title': 'Add Subject',
            'is_edit': False,
            'form_data': form_data,
            'errors': errors,
            'teachers': teachers,
        },
    )


@role_required(User.ROLE_ADMIN)
def subject_edit_view(request, pk):
    subject_obj = get_object_or_404(Subject.objects.select_related('teacher__user'), pk=pk)
    form_data = {
        'name': subject_obj.name,
        'code': subject_obj.code,
        'teacher': str(subject_obj.teacher_id) if subject_obj.teacher_id else '',
    }
    errors = {}

    if request.method == 'POST':
        updated, form_data, errors = _save_subject_from_post(request, subject_obj=subject_obj)
        if updated:
            assigned_label = updated.teacher.user.display_name if updated.teacher else 'Unassigned'
            log_activity(
                request,
                action='Subject Updated',
                module='Subjects',
                description=f'Updated subject "{updated.code} - {updated.name}" (Teacher: {assigned_label}).',
            )
            messages.success(request, f'Subject "{updated.code} - {updated.name}" updated successfully.')
            return redirect('admin_subject_list')

    teachers = TeacherProfile.objects.select_related('user').order_by('user__first_name', 'employee_id')
    return render(
        request,
        'admin_panel/subject_form.html',
        {
            'page_title': f'Edit Subject: {subject_obj.code}',
            'is_edit': True,
            'subject_obj': subject_obj,
            'form_data': form_data,
            'errors': errors,
            'teachers': teachers,
        },
    )


@role_required(User.ROLE_ADMIN)
@require_POST
def subject_delete_view(request, pk):
    subject_obj = get_object_or_404(Subject, pk=pk)
    label = f'{subject_obj.code} - {subject_obj.name}'
    subject_obj.delete()
    log_activity(
        request,
        action='Subject Deleted',
        module='Subjects',
        description=f'Deleted subject "{label}".',
    )
    messages.success(request, f'Subject "{label}" has been deleted.')
    return redirect('admin_subject_list')


# ------------------------------------------------------------------------------
# Exam Management (for teacher marks entry — no forms.py)
# ------------------------------------------------------------------------------

@role_required(User.ROLE_ADMIN)
def exam_list_view(request):
    search = clean_str(request.GET, 'q')
    qs = Exam.objects.all()
    if search:
        qs = qs.filter(name__icontains=search)

    page_obj = paginate_queryset(request, qs)
    return render(
        request,
        'admin_panel/exam_list.html',
        {
            'page_title': 'Exams',
            'page_obj': page_obj,
            'search': search,
        },
    )


def _save_exam_from_post(request, exam_obj=None):
    post = request.POST
    errors = {}
    form_data = {
        'name': clean_str(post, 'name'),
        'date': clean_str(post, 'date'),
        'maximum_marks': clean_str(post, 'maximum_marks', '100'),
    }

    if not form_data['name']:
        errors['name'] = 'Exam name is required.'
    exam_date = parse_date(form_data['date'])
    if not exam_date:
        errors['date'] = 'Enter a valid exam date.'
    max_marks = parse_positive_int(form_data['maximum_marks'], min_val=1)
    if max_marks is None:
        errors['maximum_marks'] = 'Maximum marks must be a positive integer.'

    if errors:
        return None, form_data, errors

    obj = exam_obj if exam_obj else Exam()
    obj.name = form_data['name']
    obj.date = exam_date
    obj.maximum_marks = max_marks
    obj.save()
    return obj, form_data, {}


@role_required(User.ROLE_ADMIN)
def exam_create_view(request):
    form_data = {'name': '', 'date': '', 'maximum_marks': '100'}
    errors = {}

    if request.method == 'POST':
        exam_obj, form_data, errors = _save_exam_from_post(request)
        if exam_obj:
            log_activity(
                request,
                action='Exam Created',
                module='Exams',
                description=f'Created exam "{exam_obj.name}" ({exam_obj.date}, max {exam_obj.maximum_marks}).',
            )
            messages.success(request, f'Exam "{exam_obj.name}" added successfully.')
            return redirect('admin_exam_list')

    return render(
        request,
        'admin_panel/exam_form.html',
        {
            'page_title': 'Add Exam',
            'is_edit': False,
            'form_data': form_data,
            'errors': errors,
        },
    )


@role_required(User.ROLE_ADMIN)
def exam_edit_view(request, pk):
    exam_obj = get_object_or_404(Exam, pk=pk)
    form_data = {
        'name': exam_obj.name,
        'date': exam_obj.date.isoformat(),
        'maximum_marks': str(exam_obj.maximum_marks),
    }
    errors = {}

    if request.method == 'POST':
        updated, form_data, errors = _save_exam_from_post(request, exam_obj=exam_obj)
        if updated:
            log_activity(
                request,
                action='Exam Updated',
                module='Exams',
                description=f'Updated exam "{updated.name}".',
            )
            messages.success(request, f'Exam "{updated.name}" updated successfully.')
            return redirect('admin_exam_list')

    return render(
        request,
        'admin_panel/exam_form.html',
        {
            'page_title': f'Edit Exam: {exam_obj.name}',
            'is_edit': True,
            'exam_obj': exam_obj,
            'form_data': form_data,
            'errors': errors,
        },
    )


@role_required(User.ROLE_ADMIN)
@require_POST
def exam_delete_view(request, pk):
    exam_obj = get_object_or_404(Exam, pk=pk)
    name = exam_obj.name
    exam_obj.delete()
    log_activity(
        request,
        action='Exam Deleted',
        module='Exams',
        description=f'Deleted exam "{name}".',
    )
    messages.success(request, f'Exam "{name}" has been deleted.')
    return redirect('admin_exam_list')
