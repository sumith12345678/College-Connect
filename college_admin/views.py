"""
Common views for College Connect (Stage 1).

Handles login (with web-role enforcement and inactive-user check), role-based
dashboard redirection, logout, profile view/edit, password change, and custom
403 / 404 error pages.

No forms.py is used — validation is performed directly in these view functions.
"""

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import clean_str, is_valid_email, log_activity, web_login_required
from .models import User


def home_view(request):
    """Redirect authenticated web users to their role dashboard, others to login."""
    if request.user.is_authenticated:
        if not request.user.is_active:
            logout(request)
            messages.error(request, 'Your account is inactive. Please contact the administrator.')
            return redirect('login')
        if request.user.is_mobile_role:
            logout(request)
            messages.error(request, 'Please use the mobile app.')
            return redirect('login')
        return redirect(request.user.dashboard_url_name)
    return redirect('login')


def login_view(request):
    """Common login page for Admin, Staff, and Principal."""
    if request.user.is_authenticated and request.user.is_active and request.user.is_web_role:
        return redirect(request.user.dashboard_url_name)

    error_message = ''
    entered_username = ''

    if request.method == 'POST':
        entered_username = clean_str(request.POST, 'username')
        password = request.POST.get('password', '')

        if not entered_username or not password:
            error_message = 'Please enter both username and password.'
        else:
            existing_user = User.objects.filter(username__iexact=entered_username).first()

            # Check account existence and password directly so we can show
            # clear messages for inactive accounts and mobile-only roles.
            if existing_user is not None and existing_user.check_password(password):
                if not existing_user.is_active:
                    error_message = (
                        'Your account is currently inactive. '
                        'Please contact the college administrator.'
                    )
                    log_activity(
                        request,
                        action='Login Blocked (Inactive)',
                        module='Auth',
                        description=f'Inactive account "{existing_user.username}" attempted web login.',
                        user=existing_user,
                    )
                elif existing_user.is_mobile_role:
                    error_message = 'Please use the mobile app.'
                    log_activity(
                        request,
                        action='Login Blocked (Mobile Role)',
                        module='Auth',
                        description=(
                            f'{existing_user.get_role_display()} account '
                            f'"{existing_user.username}" attempted web login.'
                        ),
                        user=existing_user,
                    )
                else:
                    user = authenticate(
                        request,
                        username=existing_user.username,
                        password=password,
                    )
                    if user is not None:
                        login(request, user)
                        log_activity(
                            request,
                            action='User Login',
                            module='Auth',
                            description=f'{user.display_name} ({user.get_role_display()}) logged in.',
                            user=user,
                        )
                        next_url = request.POST.get('next') or request.GET.get('next')
                        if next_url and url_has_allowed_host_and_scheme(
                            next_url,
                            allowed_hosts={request.get_host()},
                            require_https=request.is_secure(),
                        ):
                            return redirect(next_url)
                        return redirect(user.dashboard_url_name)
                    error_message = 'Unable to sign in. Please try again.'
            else:
                error_message = 'Invalid username or password.'

    return render(
        request,
        'login.html',
        {
            'error_message': error_message,
            'entered_username': entered_username,
            'next': request.GET.get('next', ''),
        },
    )


@require_POST
def logout_view(request):
    """Log out the current user via POST (CSRF protected)."""
    if request.user.is_authenticated:
        log_activity(
            request,
            action='User Logout',
            module='Auth',
            description=f'{request.user.display_name} logged out.',
        )
    logout(request)
    messages.info(request, 'You have been signed out successfully.')
    return redirect('login')


@web_login_required
def profile_view(request):
    """View and update the logged-in user's own profile."""
    user = request.user
    errors = {}
    form_data = {
        'first_name': user.first_name,
        'last_name': user.last_name,
        'email': user.email,
        'phone': user.phone,
        'address': user.address,
    }

    if request.method == 'POST':
        form_data = {
            'first_name': clean_str(request.POST, 'first_name'),
            'last_name': clean_str(request.POST, 'last_name'),
            'email': clean_str(request.POST, 'email'),
            'phone': clean_str(request.POST, 'phone'),
            'address': clean_str(request.POST, 'address'),
        }

        if not form_data['first_name']:
            errors['first_name'] = 'First name is required.'
        if not form_data['email']:
            errors['email'] = 'Email address is required.'
        elif not is_valid_email(form_data['email']):
            errors['email'] = 'Enter a valid email address.'
        elif User.objects.filter(email__iexact=form_data['email']).exclude(pk=user.pk).exists():
            errors['email'] = 'This email address is already in use by another account.'

        if form_data['phone'] and len(form_data['phone']) < 7:
            errors['phone'] = 'Enter a valid phone number.'

        uploaded_pic = request.FILES.get('profile_picture')
        if uploaded_pic:
            content_type = getattr(uploaded_pic, 'content_type', '') or ''
            if not content_type.startswith('image/'):
                errors['profile_picture'] = 'Please upload a valid image file (JPG, PNG, or WebP).'
            elif uploaded_pic.size > 3 * 1024 * 1024:
                errors['profile_picture'] = 'Image size must be 3 MB or smaller.'
            else:
                try:
                    from PIL import Image
                    with Image.open(uploaded_pic) as img:
                        img.verify()
                    uploaded_pic.seek(0)
                except Exception:
                    errors['profile_picture'] = 'The uploaded file is not a valid image.'

        if not errors:
            user.first_name = form_data['first_name']
            user.last_name = form_data['last_name']
            user.email = form_data['email']
            user.phone = form_data['phone']
            user.address = form_data['address']
            if uploaded_pic:
                user.profile_picture = uploaded_pic
            user.save()
            log_activity(
                request,
                action='Profile Updated',
                module='Profile',
                description=f'{user.username} updated their profile details.',
            )
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile')

    return render(
        request,
        'profile.html',
        {
            'page_title': 'My Profile',
            'form_data': form_data,
            'errors': errors,
            'staff_profile': getattr(user, 'staff_profile', None),
        },
    )


@web_login_required
def change_password_view(request):
    """Allow logged-in web users to change their password with Django validation."""
    errors = {}

    if request.method == 'POST':
        current_password = request.POST.get('current_password', '')
        new_password = request.POST.get('new_password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not current_password:
            errors['current_password'] = 'Current password is required.'
        elif not request.user.check_password(current_password):
            errors['current_password'] = 'Your current password is incorrect.'

        if not new_password:
            errors['new_password'] = 'New password is required.'
        else:
            try:
                validate_password(new_password, user=request.user)
            except ValidationError as exc:
                errors['new_password'] = ' '.join(exc.messages)

        if not confirm_password:
            errors['confirm_password'] = 'Please confirm your new password.'
        elif new_password and confirm_password != new_password:
            errors['confirm_password'] = 'Passwords do not match.'

        if current_password and new_password and current_password == new_password:
            errors['new_password'] = 'New password must be different from your current password.'

        if not errors:
            request.user.set_password(new_password)
            request.user.save()
            update_session_auth_hash(request, request.user)
            log_activity(
                request,
                action='Password Changed',
                module='Auth',
                description=f'{request.user.username} changed their account password.',
            )
            messages.success(request, 'Your password has been changed successfully.')
            return redirect('profile')

    return render(
        request,
        'change_password.html',
        {
            'page_title': 'Change Password',
            'errors': errors,
        },
    )


def error_403(request, exception=None):
    return render(
        request,
        '403.html',
        {'message': 'You do not have permission to access this resource.'},
        status=403,
    )


def error_404(request, exception=None):
    return render(
        request,
        '404.html',
        {'message': 'The page you are looking for could not be found.'},
        status=404,
    )
