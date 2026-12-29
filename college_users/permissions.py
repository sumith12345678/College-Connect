"""Role-based DRF permission classes for Stage 2 mobile APIs."""

from rest_framework.permissions import BasePermission

from college_admin.models import User


class IsMobileUser(BasePermission):
    """Allow only active Student (4), Teacher (5), and Parent (6) users."""

    message = 'Please use the web portal.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in User.MOBILE_ROLES
        )


class IsStudent(BasePermission):
    """Allow only active Student (role 4) users."""

    message = 'Only students can access this endpoint.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.ROLE_STUDENT
        )


class IsTeacher(BasePermission):
    """Allow only active Teacher (role 5) users."""

    message = 'Only teachers can access this endpoint.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.ROLE_TEACHER
        )


class IsParent(BasePermission):
    """Allow only active Parent (role 6) users."""

    message = 'Only parents can access this endpoint.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.ROLE_PARENT
        )


class IsStudentOrTeacher(BasePermission):
    """Allow only active Student (4) or Teacher (5) users (e.g., book reviews)."""

    message = 'Only students and teachers can perform this action.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in (User.ROLE_STUDENT, User.ROLE_TEACHER)
        )
