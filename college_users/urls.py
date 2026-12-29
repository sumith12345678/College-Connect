"""URL routes for College Connect Stage 2 Mobile APIs (mounted at /api/v1/)."""

from django.urls import path

from . import views

urlpatterns = [
    # Common Authentication (Roles 4, 5, 6 — DRF Token Auth)
    path('auth/login/', views.LoginAPIView.as_view(), name='api_login'),
    path('auth/token/refresh/', views.TokenRefreshAPIView.as_view(), name='api_token_refresh'),
    path('auth/logout/', views.LogoutAPIView.as_view(), name='api_logout'),
    path('auth/me/', views.MeAPIView.as_view(), name='api_me'),
    path('auth/change-password/', views.ChangePasswordAPIView.as_view(), name='api_change_password'),

    # Shared (Student, Teacher, Parent)
    path('notifications/', views.NotificationListAPIView.as_view(), name='api_notifications'),
    path('notifications/<int:pk>/read/', views.NotificationMarkReadAPIView.as_view(), name='api_notification_read'),
    path('books/', views.BookListAPIView.as_view(), name='api_books'),
    path('books/<int:pk>/', views.BookDetailAPIView.as_view(), name='api_book_detail'),
    path('books/<int:pk>/reviews/', views.BookReviewCreateAPIView.as_view(), name='api_book_review_create'),

    # Student (Role 4)
    path('student/profile/', views.StudentProfileAPIView.as_view(), name='api_student_profile'),
    path('student/marks/', views.StudentMarksAPIView.as_view(), name='api_student_marks'),
    path('student/attendance/', views.StudentAttendanceAPIView.as_view(), name='api_student_attendance'),
    path('student/attendance/summary/', views.StudentAttendanceSummaryAPIView.as_view(), name='api_student_attendance_summary'),
    path('student/skills/', views.StudentSkillListCreateAPIView.as_view(), name='api_student_skills'),
    path('student/skills/<int:pk>/', views.StudentSkillDetailAPIView.as_view(), name='api_student_skill_detail'),
    path('student/events/', views.StudentEventListAPIView.as_view(), name='api_student_events'),
    path('student/events/<int:pk>/', views.StudentEventDetailAPIView.as_view(), name='api_student_event_detail'),
    path('student/events/<int:pk>/apply/', views.StudentEventApplyAPIView.as_view(), name='api_student_event_apply'),
    path('student/my-events/', views.StudentMyEventsAPIView.as_view(), name='api_student_my_events'),
    path('student/messages/', views.StudentMessagesAPIView.as_view(), name='api_student_messages'),

    # Teacher (Role 5)
    path('teacher/profile/', views.TeacherProfileAPIView.as_view(), name='api_teacher_profile'),
    path('teacher/students/', views.TeacherStudentListAPIView.as_view(), name='api_teacher_students'),
    path('teacher/students/<int:pk>/', views.TeacherStudentDetailAPIView.as_view(), name='api_teacher_student_detail'),
    path('teacher/subjects/', views.TeacherSubjectListAPIView.as_view(), name='api_teacher_subjects'),
    path('teacher/attendance/', views.TeacherAttendanceListCreateAPIView.as_view(), name='api_teacher_attendance'),
    path('teacher/attendance/<int:pk>/', views.TeacherAttendanceUpdateAPIView.as_view(), name='api_teacher_attendance_update'),
    path('teacher/students/<int:pk>/attendance/', views.TeacherStudentAttendanceAPIView.as_view(), name='api_teacher_student_attendance'),
    path('teacher/attendance/summary/', views.TeacherAttendanceSummaryAPIView.as_view(), name='api_teacher_attendance_summary'),
    path('teacher/marks/', views.TeacherMarksListCreateAPIView.as_view(), name='api_teacher_marks'),
    path('teacher/marks/<int:pk>/', views.TeacherMarksUpdateAPIView.as_view(), name='api_teacher_marks_update'),
    path('teacher/students/<int:pk>/performance/', views.TeacherStudentPerformanceAPIView.as_view(), name='api_teacher_student_performance'),
    path('teacher/messages/', views.TeacherMessageListCreateAPIView.as_view(), name='api_teacher_messages'),

    # Parent (Role 6)
    path('parent/children/', views.ParentChildrenListAPIView.as_view(), name='api_parent_children'),
    path('parent/children/<int:pk>/', views.ParentChildDetailAPIView.as_view(), name='api_parent_child_detail'),
    path('parent/children/<int:pk>/marks/', views.ParentChildMarksAPIView.as_view(), name='api_parent_child_marks'),
    path('parent/children/<int:pk>/attendance/', views.ParentChildAttendanceAPIView.as_view(), name='api_parent_child_attendance'),
    path('parent/children/<int:pk>/attendance/summary/', views.ParentChildAttendanceSummaryAPIView.as_view(), name='api_parent_child_attendance_summary'),
    path('parent/pta-meetings/', views.ParentPTAMeetingListAPIView.as_view(), name='api_parent_pta_meetings'),
    path('parent/announcements/', views.ParentAnnouncementsAPIView.as_view(), name='api_parent_announcements'),
]
