"""
Access control decorators, activity logging, pagination, and validation helpers.

No forms.py is used in this project; all request input parsing and validation
helpers live here and inside the role view modules.
"""

from datetime import date, time
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email as django_validate_email
from django.http import JsonResponse
from django.shortcuts import redirect, render

from .models import ActivityLog, User


def is_ajax(request):
    """Return True when the request was initiated via fetch / AJAX."""
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def get_client_ip(request):
    """Extract the client IP address safely."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def log_activity(request, action, module, description, user=None):
    """Write an audit entry into ActivityLog."""
    actor = user
    if actor is None and request is not None and request.user.is_authenticated:
        actor = request.user
    ip = get_client_ip(request) if request is not None else None
    ActivityLog.objects.create(
        user=actor,
        action=action,
        module=module,
        description=description,
        ip_address=ip,
    )


def ensure_role_groups():
    """Ensure Django Group objects exist for all 6 application roles."""
    groups = {}
    for role_id, group_name in User.ROLE_GROUP_NAMES.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        groups[role_id] = group
    return groups


def sync_user_role_group(user):
    """Attach the user to their corresponding role Group (removing other role groups)."""
    groups = ensure_role_groups()
    role_group_ids = [g.pk for g in groups.values()]
    user.groups.remove(*Group.objects.filter(pk__in=role_group_ids))
    target_group = groups.get(user.role)
    if target_group:
        user.groups.add(target_group)


def role_required(*allowed_roles):
    """
    Protect a view so only authenticated, active users with one of allowed_roles
    may access it. Wrong roles receive HTTP 403 rendered with 403.html (or JSON
    for AJAX calls).
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                if is_ajax(request):
                    return JsonResponse(
                        {'success': False, 'error': 'Authentication required.'},
                        status=401,
                    )
                return redirect(f'{settings.LOGIN_URL}?next={request.path}')

            if not request.user.is_active:
                if is_ajax(request):
                    return JsonResponse(
                        {'success': False, 'error': 'Your account is inactive.'},
                        status=403,
                    )
                return render(
                    request,
                    '403.html',
                    {'message': 'Your account has been deactivated. Contact an administrator.'},
                    status=403,
                )

            if request.user.role not in allowed_roles:
                if is_ajax(request):
                    return JsonResponse(
                        {'success': False, 'error': 'You do not have permission to perform this action.'},
                        status=403,
                    )
                return render(
                    request,
                    '403.html',
                    {'message': 'You do not have permission to access this page.'},
                    status=403,
                )

            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def web_login_required(view_func):
    """Allow any authenticated, active Stage 1 web role (Admin, Staff, Principal)."""
    return role_required(User.ROLE_ADMIN, User.ROLE_STAFF, User.ROLE_PRINCIPAL)(view_func)


def paginate_queryset(request, queryset, per_page=None):
    """Paginate any queryset using ?page= query parameter."""
    page_size = per_page or getattr(settings, 'ITEMS_PER_PAGE', 10)
    paginator = Paginator(queryset, page_size)
    page_number = request.GET.get('page', 1)
    return paginator.get_page(page_number)


def clean_str(data, key, default=''):
    return (data.get(key) or default).strip()


def is_valid_email(value):
    if not value:
        return False
    try:
        django_validate_email(value)
        return True
    except ValidationError:
        return False


def parse_date(value):
    """Parse YYYY-MM-DD date string or return None."""
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        return None


def parse_time(value):
    """Parse HH:MM or HH:MM:SS time string or return None."""
    if not value:
        return None
    text = value.strip()
    try:
        if len(text) == 5:
            text += ':00'
        return time.fromisoformat(text)
    except (ValueError, AttributeError):
        return None


def parse_decimal(value):
    """Parse Decimal value or return None."""
    if value is None or str(value).strip() == '':
        return None
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None


def parse_positive_int(value, min_val=0):
    """Parse integer >= min_val or return None."""
    if value is None or str(value).strip() == '':
        return None
    try:
        num = int(str(value).strip())
        return num if num >= min_val else None
    except (ValueError, TypeError):
        return None
