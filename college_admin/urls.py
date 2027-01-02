"""URL configuration for college_admin app (Common, Admin, Principal, and Staff)."""

from django.urls import path

from . import views, views_admin, views_principal, views_staff

urlpatterns = [
    # Common / Authentication
    path('', views.home_view, name='home'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('change-password/', views.change_password_view, name='change_password'),

    # Admin Panel (Role 1) -> /admin-panel/
    path('admin-panel/', views_admin.dashboard_view, name='admin_dashboard'),
    path('admin-panel/users/', views_admin.user_list_view, name='admin_user_list'),
    path('admin-panel/users/add/', views_admin.user_create_view, name='admin_user_create'),
    path('admin-panel/users/<int:pk>/', views_admin.user_detail_view, name='admin_user_detail'),
    path('admin-panel/users/<int:pk>/edit/', views_admin.user_edit_view, name='admin_user_edit'),
    path('admin-panel/users/<int:pk>/delete/', views_admin.user_delete_view, name='admin_user_delete'),
    path('admin-panel/users/<int:pk>/toggle-active/', views_admin.user_toggle_active_ajax, name='admin_user_toggle_active'),
    path('admin-panel/roles/', views_admin.role_permissions_view, name='admin_role_permissions'),
    path('admin-panel/activity-log/', views_admin.activity_log_view, name='admin_activity_log'),
    path('admin-panel/maintenance/', views_admin.maintenance_list_view, name='admin_maintenance_list'),
    path('admin-panel/maintenance/<int:pk>/', views_admin.maintenance_detail_view, name='admin_maintenance_detail'),
    path('admin-panel/maintenance/<int:pk>/status/', views_admin.maintenance_status_ajax, name='admin_maintenance_status_ajax'),
    path('admin-panel/subjects/', views_admin.subject_list_view, name='admin_subject_list'),
    path('admin-panel/subjects/add/', views_admin.subject_create_view, name='admin_subject_create'),
    path('admin-panel/subjects/<int:pk>/edit/', views_admin.subject_edit_view, name='admin_subject_edit'),
    path('admin-panel/subjects/<int:pk>/delete/', views_admin.subject_delete_view, name='admin_subject_delete'),
    path('admin-panel/exams/', views_admin.exam_list_view, name='admin_exam_list'),
    path('admin-panel/exams/add/', views_admin.exam_create_view, name='admin_exam_create'),
    path('admin-panel/exams/<int:pk>/edit/', views_admin.exam_edit_view, name='admin_exam_edit'),
    path('admin-panel/exams/<int:pk>/delete/', views_admin.exam_delete_view, name='admin_exam_delete'),

    # Principal Portal (Role 3) -> /principal/
    path('principal/', views_principal.dashboard_view, name='principal_dashboard'),
    path('principal/teachers/', views_principal.teacher_list_view, name='principal_teacher_list'),
    path('principal/staff/', views_principal.staff_list_view, name='principal_staff_list'),
    path('principal/parents/', views_principal.parent_list_view, name='principal_parent_list'),
    path('principal/students/', views_principal.student_list_view, name='principal_student_list'),
    path('principal/notifications/', views_principal.notification_list_view, name='principal_notification_list'),
    path('principal/notifications/send/', views_principal.notification_create_view, name='principal_notification_create'),
    path('principal/pta/', views_principal.pta_list_view, name='principal_pta_list'),
    path('principal/pta/schedule/', views_principal.pta_create_view, name='principal_pta_create'),
    path('principal/pta/<int:pk>/edit/', views_principal.pta_edit_view, name='principal_pta_edit'),
    path('principal/pta/<int:pk>/notify/', views_principal.pta_notify_view, name='principal_pta_notify'),
    path('principal/pta/<int:pk>/delete/', views_principal.pta_delete_view, name='principal_pta_delete'),
    path('principal/events/', views_principal.event_list_view, name='principal_event_list'),
    path('principal/maintenance/', views_principal.maintenance_list_view, name='principal_maintenance_list'),

    # Staff Portal (Role 2) -> /staff/
    path('staff/', views_staff.dashboard_view, name='staff_dashboard'),
    path('staff/messages/', views_staff.message_list_view, name='staff_message_list'),
    path('staff/messages/compose/', views_staff.message_compose_view, name='staff_message_compose'),
    path('staff/maintenance/', views_staff.maintenance_list_view, name='staff_maintenance_list'),
    path('staff/maintenance/new/', views_staff.maintenance_create_view, name='staff_maintenance_create'),
    path('staff/maintenance/<int:pk>/', views_staff.maintenance_detail_view, name='staff_maintenance_detail'),
    path('staff/fees/', views_staff.fee_list_view, name='staff_fee_list'),
    path('staff/fees/add/', views_staff.fee_create_view, name='staff_fee_create'),
    path('staff/fees/<int:pk>/', views_staff.fee_detail_view, name='staff_fee_detail'),
    path('staff/fees/<int:pk>/edit/', views_staff.fee_edit_view, name='staff_fee_edit'),
    path('staff/fees/<int:pk>/delete/', views_staff.fee_delete_view, name='staff_fee_delete'),
    path('staff/events/', views_staff.event_list_view, name='staff_event_list'),
    path('staff/events/add/', views_staff.event_create_view, name='staff_event_create'),
    path('staff/events/<int:pk>/', views_staff.event_detail_view, name='staff_event_detail'),
    path('staff/events/<int:pk>/edit/', views_staff.event_edit_view, name='staff_event_edit'),
    path('staff/events/<int:pk>/toggle-publish/', views_staff.event_toggle_publish_view, name='staff_event_toggle_publish'),
    path('staff/events/<int:pk>/delete/', views_staff.event_delete_view, name='staff_event_delete'),
    path('staff/events/<int:pk>/registrations/', views_staff.event_registrations_view, name='staff_event_registrations'),
    path('staff/events/<int:event_pk>/registrations/<int:reg_pk>/status/', views_staff.registration_status_ajax, name='staff_registration_status_ajax'),
    path('staff/books/', views_staff.book_list_view, name='staff_book_list'),
    path('staff/books/add/', views_staff.book_create_view, name='staff_book_create'),
    path('staff/books/<int:pk>/', views_staff.book_detail_view, name='staff_book_detail'),
    path('staff/books/<int:pk>/edit/', views_staff.book_edit_view, name='staff_book_edit'),
    path('staff/books/<int:pk>/delete/', views_staff.book_delete_view, name='staff_book_delete'),
]
