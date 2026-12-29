"""Shared API response helpers, pagination, exception handler, and attendance math."""

from datetime import date
from django.utils import timezone
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .models import Attendance


def api_success(message='Success', data=None, http_status=status.HTTP_200_OK):
    """Standard success JSON response shape."""
    return Response(
        {
            'success': True,
            'message': message,
            'data': data if data is not None else {},
        },
        status=http_status,
    )


def api_error(message='Request failed', errors=None, http_status=status.HTTP_400_BAD_REQUEST):
    """Standard error JSON response shape."""
    return Response(
        {
            'success': False,
            'message': message,
            'errors': errors if errors is not None else {},
        },
        status=http_status,
    )


def custom_exception_handler(exc, context):
    """Wrap DRF exceptions in the standard {success, message, errors} format."""
    response = exception_handler(exc, context)
    if response is None:
        return response

    detail = response.data
    if isinstance(detail, dict) and 'detail' in detail:
        message = str(detail['detail'])
        errors = {}
    elif isinstance(detail, dict):
        message = 'Validation failed.'
        errors = detail
    elif isinstance(detail, list):
        message = str(detail[0]) if detail else 'Request failed.'
        errors = {'detail': detail}
    else:
        message = str(detail)
        errors = {}

    response.data = {
        'success': False,
        'message': message,
        'errors': errors,
    }
    return response


class StandardPagination(PageNumberPagination):
    """Page-number pagination for all Stage 2 list endpoints."""

    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_paginated_data(self, serializer_data):
        return {
            'count': self.page.paginator.count,
            'total_pages': self.page.paginator.num_pages,
            'current_page': self.page.number,
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
            'results': serializer_data,
        }


def paginate_response(request, queryset, serializer_class, message='Fetched successfully', context=None, extra_data=None):
    """Helper to paginate a queryset and return the standard JSON response."""
    paginator = StandardPagination()
    page = paginator.paginate_queryset(queryset, request)
    serializer = serializer_class(page, many=True, context=context or {'request': request})
    data = paginator.get_paginated_data(serializer.data)
    if extra_data:
        data.update(extra_data)
    return api_success(message=message, data=data)


def parse_month_param(month_str):
    """
    Parse 'YYYY-MM' into (year, month).
    If empty, defaults to the current year and month.
    Returns (None, None) when the input is invalid.
    """
    if not month_str:
        today = timezone.localdate()
        return today.year, today.month
    parts = month_str.strip().split('-')
    if len(parts) != 2:
        return None, None
    try:
        year = int(parts[0])
        month = int(parts[1])
        if 1 <= month <= 12 and 2000 <= year <= 2100:
            return year, month
    except ValueError:
        pass
    return None, None


def parse_date_param(date_str):
    """Parse 'YYYY-MM-DD' into a date object or return None."""
    if not date_str:
        return None
    try:
        return date.fromisoformat(date_str.strip())
    except (ValueError, AttributeError):
        return None


def calculate_monthly_attendance(queryset, year, month):
    """
    Calculate monthly attendance percentage:
    (present_days / total_marked_days) * 100, rounded to two decimals.
    """
    month_qs = queryset.filter(date__year=year, date__month=month)
    total_days = month_qs.count()
    present_days = month_qs.filter(status=Attendance.STATUS_PRESENT).count()
    absent_days = month_qs.filter(status=Attendance.STATUS_ABSENT).count()
    late_days = month_qs.filter(status=Attendance.STATUS_LATE).count()
    percentage = round((present_days / total_days) * 100, 2) if total_days > 0 else 0.0

    return {
        'month': f'{year:04d}-{month:02d}',
        'total_days': total_days,
        'present_days': present_days,
        'absent_days': absent_days,
        'late_days': late_days,
        'attendance_percentage': percentage,
    }
