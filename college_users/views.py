"""
Stage 2 Mobile REST APIs for College Connect (college_users app).

Authentication: Standard DRF Token Authentication (Authorization: Token <token>).
NO JWT is used.

Every API view has a comment right above it stating its method, URL, and purpose.
All responses follow the standard JSON format:
  Success: {"success": true, "message": "...", "data": ...}
  Error:   {"success": false, "message": "...", "errors": {...}}
"""

from django.db import transaction
from django.db.models import Avg, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from college_admin.models import (
    Book,
    BookReview,
    Event,
    EventRegistration,
    Notification,
    PTAMeeting,
    StudentProfile,
    TeacherProfile,
    User,
)
from .models import (
    Attendance,
    Exam,
    Mark,
    NotificationRead,
    StudentSkill,
    Subject,
    TeacherBookReview,
    TeacherMessage,
)
from .permissions import (
    IsMobileUser,
    IsParent,
    IsStudent,
    IsStudentOrTeacher,
    IsTeacher,
)
from .serializers import (
    AttendanceSerializer,
    BookListSerializer,
    BookReviewCreateSerializer,
    BookReviewItemSerializer,
    BulkAttendanceSerializer,
    ChangePasswordSerializer,
    EventRegistrationSerializer,
    EventSerializer,
    ExamSerializer,
    LoginSerializer,
    MarkSerializer,
    NotificationSerializer,
    PTAMeetingSerializer,
    StudentProfileSerializer,
    StudentProfileUpdateSerializer,
    StudentSkillSerializer,
    SubjectSerializer,
    TeacherMessageSerializer,
    TeacherProfileSerializer,
    UserBasicSerializer,
)
from .utils import (
    api_error,
    api_success,
    calculate_monthly_attendance,
    paginate_response,
    parse_date_param,
    parse_month_param,
)


def _get_notifications_for_user(user):
    """Return published Stage 1 notifications visible to the given mobile role."""
    role_audiences = {
        User.ROLE_STUDENT: [Notification.AUDIENCE_ALL, Notification.AUDIENCE_STUDENTS],
        User.ROLE_TEACHER: [Notification.AUDIENCE_ALL, Notification.AUDIENCE_TEACHERS],
        User.ROLE_PARENT: [Notification.AUDIENCE_ALL, Notification.AUDIENCE_PARENTS],
    }
    audiences = role_audiences.get(user.role, [Notification.AUDIENCE_ALL])
    return Notification.objects.filter(
        is_published=True,
        audience__in=audiences,
    ).select_related('sender').order_by('-created_at')


def _get_student_profile(user):
    return get_object_or_404(StudentProfile.objects.select_related('user'), user=user)


def _get_teacher_profile(user):
    return get_object_or_404(TeacherProfile.objects.select_related('user'), user=user)


def _get_linked_child(parent_user, child_id):
    return get_object_or_404(
        StudentProfile.objects.select_related('user').prefetch_related('parents'),
        pk=child_id,
        parents=parent_user,
    )


# ==============================================================================
# API: GET /api/docs/
# Purpose: Simple JSON documentation listing all Stage 2 DRF Token endpoints.
# ==============================================================================
class APIDocsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        docs = {
            'title': 'College Connect Stage 2 Mobile API',
            'version': 'v1',
            'base_url': request.build_absolute_uri('/api/v1/'),
            'authentication': {
                'type': 'DRF Token Authentication',
                'header': 'Authorization: Token <your_token>',
                'note': 'Only Student (4), Teacher (5), and Parent (6) can use mobile APIs.',
            },
            'endpoints': {
                'auth': [
                    'POST /api/v1/auth/login/',
                    'POST /api/v1/auth/token/refresh/',
                    'POST /api/v1/auth/logout/',
                    'GET  /api/v1/auth/me/',
                    'POST /api/v1/auth/change-password/',
                ],
                'shared': [
                    'GET  /api/v1/notifications/',
                    'POST /api/v1/notifications/{id}/read/',
                    'GET  /api/v1/books/',
                    'GET  /api/v1/books/{id}/',
                    'POST /api/v1/books/{id}/reviews/',
                ],
                'student': [
                    'GET, PATCH /api/v1/student/profile/',
                    'GET        /api/v1/student/marks/?exam={id}',
                    'GET        /api/v1/student/attendance/?month=YYYY-MM',
                    'GET        /api/v1/student/attendance/summary/?month=YYYY-MM',
                    'GET, POST  /api/v1/student/skills/',
                    'PUT, PATCH, DELETE /api/v1/student/skills/{id}/',
                    'GET        /api/v1/student/events/',
                    'GET        /api/v1/student/events/{id}/',
                    'POST       /api/v1/student/events/{id}/apply/',
                    'GET        /api/v1/student/my-events/',
                    'GET        /api/v1/student/messages/',
                ],
                'teacher': [
                    'GET        /api/v1/teacher/profile/',
                    'GET        /api/v1/teacher/students/?q=&department=&semester=',
                    'GET        /api/v1/teacher/students/{id}/',
                    'GET        /api/v1/teacher/subjects/',
                    'GET, POST  /api/v1/teacher/attendance/?date=YYYY-MM-DD',
                    'PATCH      /api/v1/teacher/attendance/{id}/',
                    'GET        /api/v1/teacher/students/{id}/attendance/?month=YYYY-MM',
                    'GET        /api/v1/teacher/attendance/summary/?month=YYYY-MM',
                    'GET, POST  /api/v1/teacher/marks/?student=&subject=&exam=',
                    'PUT        /api/v1/teacher/marks/{id}/',
                    'GET        /api/v1/teacher/students/{id}/performance/',
                    'GET, POST  /api/v1/teacher/messages/',
                ],
                'parent': [
                    'GET /api/v1/parent/children/',
                    'GET /api/v1/parent/children/{id}/',
                    'GET /api/v1/parent/children/{id}/marks/?exam={id}',
                    'GET /api/v1/parent/children/{id}/attendance/?month=YYYY-MM',
                    'GET /api/v1/parent/children/{id}/attendance/summary/?month=YYYY-MM',
                    'GET /api/v1/parent/pta-meetings/',
                    'GET /api/v1/parent/announcements/',
                ],
            },
        }
        return api_success('College Connect Stage 2 API docs', docs)


# ------------------------------------------------------------------------------
# COMMON AUTHENTICATION APIs (Roles 4, 5, 6 — Normal DRF Token Auth)
# ------------------------------------------------------------------------------

# ==============================================================================
# API: POST /api/v1/auth/login/
# Purpose: Login with username & password; returns DRF Token and user details.
#          Blocks web roles (Admin, Staff, Principal) with "Please use the web portal."
#          Blocks inactive users with HTTP 403.
# ==============================================================================
class LoginAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)

        username = serializer.validated_data['username'].strip()
        password = serializer.validated_data['password']

        user = User.objects.filter(username__iexact=username).first()
        if user is None or not user.check_password(password):
            return api_error('Invalid username or password.', http_status=status.HTTP_401_UNAUTHORIZED)

        if not user.is_active:
            return api_error(
                'Your account is inactive. Please contact the administrator.',
                http_status=status.HTTP_403_FORBIDDEN,
            )

        if user.role in User.WEB_ROLES:
            return api_error('Please use the web portal.', http_status=status.HTTP_403_FORBIDDEN)

        token, _ = Token.objects.get_or_create(user=user)
        user_data = UserBasicSerializer(user, context={'request': request}).data

        return api_success(
            'Login successful.',
            {
                'token': token.key,
                'token_type': 'Token',
                'user': user_data,
            },
        )


# ==============================================================================
# API: POST /api/v1/auth/token/refresh/
# Purpose: Rotate the current DRF token (deletes old token and issues a new one).
# ==============================================================================
class TokenRefreshAPIView(APIView):
    permission_classes = [IsMobileUser]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        new_token = Token.objects.create(user=request.user)
        return api_success(
            'Token refreshed successfully.',
            {
                'token': new_token.key,
                'token_type': 'Token',
            },
        )


# ==============================================================================
# API: POST /api/v1/auth/logout/
# Purpose: Delete the user's DRF token to log them out.
# ==============================================================================
class LogoutAPIView(APIView):
    permission_classes = [IsMobileUser]

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return api_success('Logged out successfully.')


# ==============================================================================
# API: GET /api/v1/auth/me/
# Purpose: Get the currently authenticated mobile user and role details.
# ==============================================================================
class MeAPIView(APIView):
    permission_classes = [IsMobileUser]

    def get(self, request):
        user_data = UserBasicSerializer(request.user, context={'request': request}).data
        profile_data = None
        if request.user.role == User.ROLE_STUDENT and hasattr(request.user, 'student_profile'):
            sp = request.user.student_profile
            profile_data = {
                'student_id': sp.id,
                'roll_number': sp.roll_number,
                'department': sp.department,
                'semester': sp.semester,
                'batch': sp.batch,
            }
        elif request.user.role == User.ROLE_TEACHER and hasattr(request.user, 'teacher_profile'):
            tp = request.user.teacher_profile
            profile_data = {
                'teacher_id': tp.id,
                'employee_id': tp.employee_id,
                'department': tp.department,
                'designation': tp.designation,
            }
        elif request.user.role == User.ROLE_PARENT:
            profile_data = {
                'children_count': request.user.children_profiles.count(),
            }

        user_data['profile'] = profile_data
        return api_success('Current user fetched successfully.', user_data)


# ==============================================================================
# API: POST /api/v1/auth/change-password/
# Purpose: Change the logged-in mobile user's password and issue a new DRF token.
# ==============================================================================
class ChangePasswordAPIView(APIView):
    permission_classes = [IsMobileUser]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)

        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])

        Token.objects.filter(user=user).delete()
        new_token = Token.objects.create(user=user)

        return api_success(
            'Password changed successfully.',
            {
                'token': new_token.key,
                'token_type': 'Token',
            },
        )


# ------------------------------------------------------------------------------
# SHARED APIs (Student, Teacher, and Parent)
# ------------------------------------------------------------------------------

# ==============================================================================
# API: GET /api/v1/notifications/
# Purpose: List notifications meant for the user's role with read/unread status.
# ==============================================================================
class NotificationListAPIView(APIView):
    permission_classes = [IsMobileUser]

    def get(self, request):
        qs = _get_notifications_for_user(request.user)
        read_ids = set(
            NotificationRead.objects.filter(user=request.user).values_list('notification_id', flat=True)
        )

        is_read_filter = request.query_params.get('is_read', '').strip().lower()
        if is_read_filter == 'true':
            qs = qs.filter(id__in=read_ids)
        elif is_read_filter == 'false':
            qs = qs.exclude(id__in=read_ids)

        note_type = request.query_params.get('type', '').strip()
        if note_type:
            qs = qs.filter(notification_type=note_type)

        unread_count = _get_notifications_for_user(request.user).exclude(id__in=read_ids).count()
        return paginate_response(
            request,
            qs,
            NotificationSerializer,
            message='Notifications fetched successfully.',
            context={'request': request, 'read_ids': read_ids},
            extra_data={'unread_count': unread_count},
        )


# ==============================================================================
# API: POST /api/v1/notifications/{id}/read/
# Purpose: Mark a visible notification as read for the current user.
# ==============================================================================
class NotificationMarkReadAPIView(APIView):
    permission_classes = [IsMobileUser]

    def post(self, request, pk):
        note = get_object_or_404(_get_notifications_for_user(request.user), pk=pk)
        NotificationRead.objects.get_or_create(notification=note, user=request.user)
        return api_success(
            'Notification marked as read.',
            {'notification_id': note.id, 'is_read': True},
        )


# ==============================================================================
# API: GET /api/v1/books/
# Purpose: List library books with optional search (?q=) and availability filter.
# ==============================================================================
class BookListAPIView(APIView):
    permission_classes = [IsMobileUser]

    def get(self, request):
        qs = Book.objects.prefetch_related('reviews', 'teacher_reviews').all()
        search = request.query_params.get('q', '').strip()
        if search:
            qs = qs.filter(
                Q(title__icontains=search)
                | Q(author__icontains=search)
                | Q(category__icontains=search)
                | Q(isbn__icontains=search)
            )
        available = request.query_params.get('available', '').strip().lower()
        if available == 'true':
            qs = qs.filter(is_available=True)
        elif available == 'false':
            qs = qs.filter(is_available=False)

        return paginate_response(
            request,
            qs,
            BookListSerializer,
            message='Books fetched successfully.',
        )


# ==============================================================================
# API: GET /api/v1/books/{id}/
# Purpose: Get single library book details along with student & teacher reviews.
# ==============================================================================
class BookDetailAPIView(APIView):
    permission_classes = [IsMobileUser]

    def get(self, request, pk):
        book = get_object_or_404(
            Book.objects.prefetch_related('reviews__student__user', 'teacher_reviews__teacher__user'),
            pk=pk,
        )

        combined_reviews = []
        for rev in book.reviews.all():
            combined_reviews.append({
                'id': rev.id,
                'reviewer_name': rev.student.user.display_name,
                'reviewer_role': 'Student',
                'rating': rev.rating,
                'comment': rev.comment,
                'created_at': rev.created_at,
            })
        for rev in book.teacher_reviews.all():
            combined_reviews.append({
                'id': rev.id,
                'reviewer_name': rev.teacher.user.display_name,
                'reviewer_role': 'Teacher',
                'rating': rev.rating,
                'comment': rev.comment,
                'created_at': rev.created_at,
            })
        combined_reviews.sort(key=lambda r: r['created_at'], reverse=True)

        avg_rating = (
            round(sum(r['rating'] for r in combined_reviews) / len(combined_reviews), 1)
            if combined_reviews
            else None
        )

        data = {
            'id': book.id,
            'title': book.title,
            'author': book.author,
            'isbn': book.isbn,
            'category': book.category,
            'publisher': book.publisher,
            'total_copies': book.total_copies,
            'available_copies': book.available_copies,
            'is_available': book.is_available,
            'shelf_location': book.shelf_location,
            'description': book.description,
            'average_rating': avg_rating,
            'review_count': len(combined_reviews),
            'reviews': BookReviewItemSerializer(combined_reviews, many=True).data,
        }
        return api_success('Book details fetched successfully.', data)


# ==============================================================================
# API: POST /api/v1/books/{id}/reviews/
# Purpose: Submit a book review (Student and Teacher only; Parent gets 403).
# ==============================================================================
class BookReviewCreateAPIView(APIView):
    permission_classes = [IsStudentOrTeacher]

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        serializer = BookReviewCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)

        rating = serializer.validated_data['rating']
        comment = serializer.validated_data['comment'].strip()

        if request.user.role == User.ROLE_STUDENT:
            student = _get_student_profile(request.user)
            if BookReview.objects.filter(book=book, student=student).exists():
                return api_error('You have already reviewed this book.', http_status=status.HTTP_400_BAD_REQUEST)
            rev = BookReview.objects.create(
                book=book,
                student=student,
                rating=rating,
                comment=comment,
            )
            payload = {
                'id': rev.id,
                'reviewer_name': request.user.display_name,
                'reviewer_role': 'Student',
                'rating': rev.rating,
                'comment': rev.comment,
                'created_at': rev.created_at,
            }
        else:
            teacher = _get_teacher_profile(request.user)
            if TeacherBookReview.objects.filter(book=book, teacher=teacher).exists():
                return api_error('You have already reviewed this book.', http_status=status.HTTP_400_BAD_REQUEST)
            rev = TeacherBookReview.objects.create(
                book=book,
                teacher=teacher,
                rating=rating,
                comment=comment,
            )
            payload = {
                'id': rev.id,
                'reviewer_name': request.user.display_name,
                'reviewer_role': 'Teacher',
                'rating': rev.rating,
                'comment': rev.comment,
                'created_at': rev.created_at,
            }

        return api_success(
            'Review submitted successfully.',
            BookReviewItemSerializer(payload).data,
            http_status=status.HTTP_201_CREATED,
        )


# ------------------------------------------------------------------------------
# STUDENT APIs (/api/v1/student/ — Role 4 only)
# ------------------------------------------------------------------------------

# ==============================================================================
# API: GET, PATCH /api/v1/student/profile/
# Purpose: View student profile; update phone and profile_picture only.
# ==============================================================================
class StudentProfileAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        data = StudentProfileSerializer(student, context={'request': request}).data
        return api_success('Student profile fetched successfully.', data)

    def patch(self, request):
        student = _get_student_profile(request.user)
        serializer = StudentProfileUpdateSerializer(data=request.data, partial=True)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)

        user = student.user
        updated = False
        if 'phone' in serializer.validated_data:
            user.phone = serializer.validated_data['phone']
            updated = True
        if 'profile_picture' in serializer.validated_data:
            user.profile_picture = serializer.validated_data['profile_picture']
            updated = True
        if updated:
            user.save()

        data = StudentProfileSerializer(student, context={'request': request}).data
        return api_success('Profile updated successfully.', data)


# ==============================================================================
# API: GET /api/v1/student/marks/
# Purpose: View logged-in student's subject-wise marks (filter by ?exam= or ?subject=).
# ==============================================================================
class StudentMarksAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        qs = Mark.objects.filter(student=student).select_related(
            'student__user', 'subject', 'exam', 'entered_by'
        )
        exam_id = request.query_params.get('exam', '').strip()
        if exam_id.isdigit():
            qs = qs.filter(exam_id=int(exam_id))
        subject_id = request.query_params.get('subject', '').strip()
        if subject_id.isdigit():
            qs = qs.filter(subject_id=int(subject_id))

        return paginate_response(request, qs, MarkSerializer, message='Marks fetched successfully.')


# ==============================================================================
# API: GET /api/v1/student/attendance/
# Purpose: View logged-in student's attendance records (filter by ?month=YYYY-MM).
# ==============================================================================
class StudentAttendanceAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        qs = Attendance.objects.filter(student=student).select_related('student__user', 'marked_by')

        month_str = request.query_params.get('month', '').strip()
        if month_str:
            year, month = parse_month_param(month_str)
            if year is None:
                return api_error('Invalid month format. Use YYYY-MM.')
            qs = qs.filter(date__year=year, date__month=month)

        return paginate_response(request, qs, AttendanceSerializer, message='Attendance fetched successfully.')


# ==============================================================================
# API: GET /api/v1/student/attendance/summary/
# Purpose: Monthly attendance percentage for the logged-in student (?month=YYYY-MM).
# ==============================================================================
class StudentAttendanceSummaryAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        year, month = parse_month_param(request.query_params.get('month', ''))
        if year is None:
            return api_error('Invalid month format. Use YYYY-MM.')
        summary = calculate_monthly_attendance(Attendance.objects.filter(student=student), year, month)
        return api_success('Attendance summary fetched successfully.', summary)


# ==============================================================================
# API: GET, POST /api/v1/student/skills/
# Purpose: List and add skills for the logged-in student.
# ==============================================================================
class StudentSkillListCreateAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        qs = StudentSkill.objects.filter(student=student)
        return paginate_response(request, qs, StudentSkillSerializer, message='Skills fetched successfully.')

    def post(self, request):
        student = _get_student_profile(request.user)
        serializer = StudentSkillSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)
        skill = serializer.save(student=student)
        return api_success(
            'Skill added successfully.',
            StudentSkillSerializer(skill).data,
            http_status=status.HTTP_201_CREATED,
        )


# ==============================================================================
# API: PUT, PATCH, DELETE /api/v1/student/skills/{id}/
# Purpose: Update or delete one of the logged-in student's own skills.
# ==============================================================================
class StudentSkillDetailAPIView(APIView):
    permission_classes = [IsStudent]

    def put(self, request, pk):
        student = _get_student_profile(request.user)
        skill = get_object_or_404(StudentSkill, pk=pk, student=student)
        serializer = StudentSkillSerializer(skill, data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return api_success('Skill updated successfully.', serializer.data)

    def patch(self, request, pk):
        student = _get_student_profile(request.user)
        skill = get_object_or_404(StudentSkill, pk=pk, student=student)
        serializer = StudentSkillSerializer(skill, data=request.data, partial=True)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return api_success('Skill updated successfully.', serializer.data)

    def delete(self, request, pk):
        student = _get_student_profile(request.user)
        skill = get_object_or_404(StudentSkill, pk=pk, student=student)
        skill.delete()
        return api_success('Skill deleted successfully.')


# ==============================================================================
# API: GET /api/v1/student/events/
# Purpose: List upcoming published college events.
# ==============================================================================
class StudentEventListAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        today = timezone.localdate()
        qs = Event.objects.filter(is_published=True, event_date__gte=today).order_by('event_date', 'event_time')
        reg_map = dict(
            EventRegistration.objects.filter(student=student).values_list('event_id', 'status')
        )
        return paginate_response(
            request,
            qs,
            EventSerializer,
            message='Upcoming events fetched successfully.',
            context={'request': request, 'reg_map': reg_map},
        )


# ==============================================================================
# API: GET /api/v1/student/events/{id}/
# Purpose: View details of a published college event.
# ==============================================================================
class StudentEventDetailAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request, pk):
        student = _get_student_profile(request.user)
        event = get_object_or_404(Event, pk=pk, is_published=True)
        reg = EventRegistration.objects.filter(event=event, student=student).first()
        reg_map = {event.id: reg.status} if reg else {}
        data = EventSerializer(event, context={'request': request, 'reg_map': reg_map}).data
        return api_success('Event details fetched successfully.', data)


# ==============================================================================
# API: POST /api/v1/student/events/{id}/apply/
# Purpose: Apply for a published event; blocks duplicate applications.
# ==============================================================================
class StudentEventApplyAPIView(APIView):
    permission_classes = [IsStudent]

    def post(self, request, pk):
        student = _get_student_profile(request.user)
        event = get_object_or_404(Event, pk=pk, is_published=True)
        if EventRegistration.objects.filter(event=event, student=student).exists():
            return api_error('You have already applied for this event.', http_status=status.HTTP_400_BAD_REQUEST)

        reg = EventRegistration.objects.create(event=event, student=student)
        return api_success(
            'Applied for event successfully.',
            EventRegistrationSerializer(reg).data,
            http_status=status.HTTP_201_CREATED,
        )


# ==============================================================================
# API: GET /api/v1/student/my-events/
# Purpose: View the logged-in student's event applications and statuses.
# ==============================================================================
class StudentMyEventsAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        qs = EventRegistration.objects.filter(student=student).select_related('event').order_by('-applied_at')
        return paginate_response(
            request,
            qs,
            EventRegistrationSerializer,
            message='My event applications fetched successfully.',
        )


# ==============================================================================
# API: GET /api/v1/student/messages/
# Purpose: View messages sent by teachers to the logged-in student.
# ==============================================================================
class StudentMessagesAPIView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        student = _get_student_profile(request.user)
        qs = TeacherMessage.objects.filter(students=student).select_related('teacher__user').prefetch_related('students__user')
        return paginate_response(
            request,
            qs,
            TeacherMessageSerializer,
            message='Messages fetched successfully.',
        )


# ------------------------------------------------------------------------------
# TEACHER APIs (/api/v1/teacher/ — Role 5 only)
# ------------------------------------------------------------------------------

# ==============================================================================
# API: GET /api/v1/teacher/profile/
# Purpose: View logged-in teacher's profile.
# ==============================================================================
class TeacherProfileAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        teacher = _get_teacher_profile(request.user)
        data = TeacherProfileSerializer(teacher, context={'request': request}).data
        return api_success('Teacher profile fetched successfully.', data)


# ==============================================================================
# API: GET /api/v1/teacher/students/
# Purpose: List students with optional search (?q=), ?department=, and ?semester=.
# ==============================================================================
class TeacherStudentListAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        qs = StudentProfile.objects.select_related('user').all()
        search = request.query_params.get('q', '').strip()
        if search:
            qs = qs.filter(
                Q(roll_number__icontains=search)
                | Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(user__email__icontains=search)
                | Q(department__icontains=search)
            )
        department = request.query_params.get('department', '').strip()
        if department:
            qs = qs.filter(department__iexact=department)
        semester = request.query_params.get('semester', '').strip()
        if semester.isdigit():
            qs = qs.filter(semester=int(semester))

        return paginate_response(
            request,
            qs,
            StudentProfileSerializer,
            message='Students fetched successfully.',
        )


# ==============================================================================
# API: GET /api/v1/teacher/students/{id}/
# Purpose: View details of a single student.
# ==============================================================================
class TeacherStudentDetailAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request, pk):
        student = get_object_or_404(StudentProfile.objects.select_related('user'), pk=pk)
        data = StudentProfileSerializer(student, context={'request': request}).data
        return api_success('Student details fetched successfully.', data)


# ==============================================================================
# API: GET /api/v1/teacher/subjects/
# Purpose: List subjects assigned to the logged-in teacher.
# ==============================================================================
class TeacherSubjectListAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        teacher = _get_teacher_profile(request.user)
        qs = Subject.objects.filter(teacher=teacher).select_related('teacher__user')
        return paginate_response(request, qs, SubjectSerializer, message='Subjects fetched successfully.')


# ==============================================================================
# API: GET, POST /api/v1/teacher/attendance/
# Purpose: GET  - Daily attendance records (filter by ?date=YYYY-MM-DD).
#          POST - Mark attendance for many students on one date in one request.
# ==============================================================================
class TeacherAttendanceListCreateAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        qs = Attendance.objects.select_related('student__user', 'marked_by').all()
        date_str = request.query_params.get('date', '').strip()
        if date_str:
            parsed = parse_date_param(date_str)
            if not parsed:
                return api_error('Invalid date format. Use YYYY-MM-DD.')
            qs = qs.filter(date=parsed)
        student_id = request.query_params.get('student', '').strip()
        if student_id.isdigit():
            qs = qs.filter(student_id=int(student_id))

        return paginate_response(request, qs, AttendanceSerializer, message='Attendance fetched successfully.')

    def post(self, request):
        serializer = BulkAttendanceSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)

        att_date = serializer.validated_data['date']
        records = serializer.validated_data['records']
        student_ids = [item['student_id'] for item in records]
        students_map = {
            s.id: s for s in StudentProfile.objects.filter(id__in=student_ids).select_related('user')
        }

        missing = [sid for sid in student_ids if sid not in students_map]
        if missing:
            return api_error('One or more students were not found.', {'student_ids': missing})

        saved = []
        with transaction.atomic():
            for item in records:
                student = students_map[item['student_id']]
                existing = Attendance.objects.filter(student=student, date=att_date).first()
                if existing:
                    if existing.marked_by_id and existing.marked_by_id != request.user.id:
                        return api_error(
                            f'Attendance for {student.roll_number} on {att_date} was marked by another teacher.',
                            http_status=status.HTTP_403_FORBIDDEN,
                        )
                    existing.status = item['status']
                    existing.marked_by = request.user
                    existing.save(update_fields=['status', 'marked_by', 'updated_at'])
                    saved.append(existing)
                else:
                    saved.append(
                        Attendance.objects.create(
                            student=student,
                            date=att_date,
                            status=item['status'],
                            marked_by=request.user,
                        )
                    )

        return api_success(
            f'Attendance saved for {len(saved)} student(s).',
            AttendanceSerializer(saved, many=True).data,
            http_status=status.HTTP_201_CREATED,
        )


# ==============================================================================
# API: PATCH /api/v1/teacher/attendance/{id}/
# Purpose: Correct an attendance record (only if marked by this teacher).
# ==============================================================================
class TeacherAttendanceUpdateAPIView(APIView):
    permission_classes = [IsTeacher]

    def patch(self, request, pk):
        record = get_object_or_404(Attendance.objects.select_related('student__user', 'marked_by'), pk=pk)
        if record.marked_by_id != request.user.id:
            return api_error(
                'You can only edit attendance records that you marked.',
                http_status=status.HTTP_403_FORBIDDEN,
            )

        serializer = AttendanceSerializer(record, data=request.data, partial=True)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return api_success('Attendance updated successfully.', serializer.data)


# ==============================================================================
# API: GET /api/v1/teacher/students/{id}/attendance/
# Purpose: View one student's attendance history (filter by ?month=YYYY-MM).
# ==============================================================================
class TeacherStudentAttendanceAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request, pk):
        student = get_object_or_404(StudentProfile.objects.select_related('user'), pk=pk)
        qs = Attendance.objects.filter(student=student).select_related('student__user', 'marked_by')
        month_str = request.query_params.get('month', '').strip()
        if month_str:
            year, month = parse_month_param(month_str)
            if year is None:
                return api_error('Invalid month format. Use YYYY-MM.')
            qs = qs.filter(date__year=year, date__month=month)

        return paginate_response(request, qs, AttendanceSerializer, message='Student attendance fetched successfully.')


# ==============================================================================
# API: GET /api/v1/teacher/attendance/summary/
# Purpose: Monthly attendance percentages for students (?month=YYYY-MM, optional ?student=).
# ==============================================================================
class TeacherAttendanceSummaryAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        year, month = parse_month_param(request.query_params.get('month', ''))
        if year is None:
            return api_error('Invalid month format. Use YYYY-MM.')

        students = StudentProfile.objects.select_related('user').all()
        student_id = request.query_params.get('student', '').strip()
        if student_id.isdigit():
            students = students.filter(pk=int(student_id))

        results = []
        for s in students:
            summary = calculate_monthly_attendance(
                Attendance.objects.filter(student=s),
                year,
                month,
            )
            summary.update({
                'student_id': s.id,
                'roll_number': s.roll_number,
                'student_name': s.user.display_name,
            })
            results.append(summary)

        return api_success(
            'Monthly attendance summary fetched successfully.',
            {'month': f'{year:04d}-{month:02d}', 'results': results},
        )


# ==============================================================================
# API: GET, POST /api/v1/teacher/marks/
# Purpose: GET  - List marks (filter by ?student=, ?subject=, ?exam=).
#          POST - Add subject-wise marks for a student.
# ==============================================================================
class TeacherMarksListCreateAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        qs = Mark.objects.select_related('student__user', 'subject', 'exam', 'entered_by').all()
        student_id = request.query_params.get('student', '').strip()
        if student_id.isdigit():
            qs = qs.filter(student_id=int(student_id))
        subject_id = request.query_params.get('subject', '').strip()
        if subject_id.isdigit():
            qs = qs.filter(subject_id=int(subject_id))
        exam_id = request.query_params.get('exam', '').strip()
        if exam_id.isdigit():
            qs = qs.filter(exam_id=int(exam_id))

        return paginate_response(request, qs, MarkSerializer, message='Marks fetched successfully.')

    def post(self, request):
        serializer = MarkSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)
        mark = serializer.save(entered_by=request.user)
        return api_success(
            'Marks added successfully.',
            MarkSerializer(mark).data,
            http_status=status.HTTP_201_CREATED,
        )


# ==============================================================================
# API: PUT /api/v1/teacher/marks/{id}/
# Purpose: Update marks (only if entered by this teacher).
# ==============================================================================
class TeacherMarksUpdateAPIView(APIView):
    permission_classes = [IsTeacher]

    def put(self, request, pk):
        mark = get_object_or_404(Mark.objects.select_related('student__user', 'subject', 'exam', 'entered_by'), pk=pk)
        if mark.entered_by_id != request.user.id:
            return api_error(
                'You can only edit marks that you entered.',
                http_status=status.HTTP_403_FORBIDDEN,
            )

        serializer = MarkSerializer(mark, data=request.data, partial=True)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)
        serializer.save()
        return api_success('Marks updated successfully.', serializer.data)


# ==============================================================================
# API: GET /api/v1/teacher/students/{id}/performance/
# Purpose: View a student's marks and attendance summary together.
# ==============================================================================
class TeacherStudentPerformanceAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request, pk):
        student = get_object_or_404(StudentProfile.objects.select_related('user'), pk=pk)
        marks_qs = Mark.objects.filter(student=student).select_related('subject', 'exam', 'entered_by', 'student__user')

        year, month = parse_month_param(request.query_params.get('month', ''))
        if year is None:
            return api_error('Invalid month format. Use YYYY-MM.')
        attendance_summary = calculate_monthly_attendance(
            Attendance.objects.filter(student=student),
            year,
            month,
        )

        data = {
            'student': StudentProfileSerializer(student, context={'request': request}).data,
            'marks': MarkSerializer(marks_qs, many=True).data,
            'attendance_summary': attendance_summary,
        }
        return api_success('Student performance fetched successfully.', data)


# ==============================================================================
# API: GET, POST /api/v1/teacher/messages/
# Purpose: GET  - List messages sent by the logged-in teacher.
#          POST - Send a message to selected students.
# ==============================================================================
class TeacherMessageListCreateAPIView(APIView):
    permission_classes = [IsTeacher]

    def get(self, request):
        teacher = _get_teacher_profile(request.user)
        qs = TeacherMessage.objects.filter(teacher=teacher).select_related('teacher__user').prefetch_related('students__user')
        return paginate_response(
            request,
            qs,
            TeacherMessageSerializer,
            message='Sent messages fetched successfully.',
        )

    def post(self, request):
        teacher = _get_teacher_profile(request.user)
        serializer = TeacherMessageSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error('Validation failed.', serializer.errors, status.HTTP_400_BAD_REQUEST)

        student_ids = serializer.validated_data.pop('student_ids')
        students = list(StudentProfile.objects.filter(id__in=student_ids).select_related('user'))
        if not students:
            return api_error('No valid student recipients found.', {'student_ids': 'Provide valid student IDs.'})

        msg = TeacherMessage.objects.create(
            teacher=teacher,
            subject=serializer.validated_data['subject'],
            body=serializer.validated_data['body'],
        )
        msg.students.set(students)
        return api_success(
            'Message sent successfully.',
            TeacherMessageSerializer(msg).data,
            http_status=status.HTTP_201_CREATED,
        )


# ------------------------------------------------------------------------------
# PARENT APIs (/api/v1/parent/ — Role 6 only)
# ------------------------------------------------------------------------------

# ==============================================================================
# API: GET /api/v1/parent/children/
# Purpose: List children linked to the logged-in parent.
# ==============================================================================
class ParentChildrenListAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request):
        qs = request.user.children_profiles.select_related('user').all()
        return paginate_response(
            request,
            qs,
            StudentProfileSerializer,
            message='Linked children fetched successfully.',
        )


# ==============================================================================
# API: GET /api/v1/parent/children/{id}/
# Purpose: View one linked child's profile and academic summary.
# ==============================================================================
class ParentChildDetailAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request, pk):
        child = _get_linked_child(request.user, pk)
        year, month = parse_month_param('')
        data = StudentProfileSerializer(child, context={'request': request}).data
        data['attendance_summary'] = calculate_monthly_attendance(
            Attendance.objects.filter(student=child),
            year,
            month,
        )
        data['marks_count'] = Mark.objects.filter(student=child).count()
        return api_success('Child profile fetched successfully.', data)


# ==============================================================================
# API: GET /api/v1/parent/children/{id}/marks/
# Purpose: View a linked child's subject-wise marks (filter by ?exam=).
# ==============================================================================
class ParentChildMarksAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request, pk):
        child = _get_linked_child(request.user, pk)
        qs = Mark.objects.filter(student=child).select_related('student__user', 'subject', 'exam', 'entered_by')
        exam_id = request.query_params.get('exam', '').strip()
        if exam_id.isdigit():
            qs = qs.filter(exam_id=int(exam_id))
        return paginate_response(request, qs, MarkSerializer, message='Child marks fetched successfully.')


# ==============================================================================
# API: GET /api/v1/parent/children/{id}/attendance/
# Purpose: View a linked child's attendance records (filter by ?month=YYYY-MM).
# ==============================================================================
class ParentChildAttendanceAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request, pk):
        child = _get_linked_child(request.user, pk)
        qs = Attendance.objects.filter(student=child).select_related('student__user', 'marked_by')
        month_str = request.query_params.get('month', '').strip()
        if month_str:
            year, month = parse_month_param(month_str)
            if year is None:
                return api_error('Invalid month format. Use YYYY-MM.')
            qs = qs.filter(date__year=year, date__month=month)
        return paginate_response(request, qs, AttendanceSerializer, message='Child attendance fetched successfully.')


# ==============================================================================
# API: GET /api/v1/parent/children/{id}/attendance/summary/
# Purpose: Monthly attendance percentage for a linked child (?month=YYYY-MM).
# ==============================================================================
class ParentChildAttendanceSummaryAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request, pk):
        child = _get_linked_child(request.user, pk)
        year, month = parse_month_param(request.query_params.get('month', ''))
        if year is None:
            return api_error('Invalid month format. Use YYYY-MM.')
        summary = calculate_monthly_attendance(
            Attendance.objects.filter(student=child),
            year,
            month,
        )
        summary['student_id'] = child.id
        summary['roll_number'] = child.roll_number
        return api_success('Child attendance summary fetched successfully.', summary)


# ==============================================================================
# API: GET /api/v1/parent/pta-meetings/
# Purpose: List published PTA meetings.
# ==============================================================================
class ParentPTAMeetingListAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request):
        qs = PTAMeeting.objects.filter(is_published=True).order_by('meeting_date', 'meeting_time')
        return paginate_response(request, qs, PTAMeetingSerializer, message='PTA meetings fetched successfully.')


# ==============================================================================
# API: GET /api/v1/parent/announcements/
# Purpose: List Principal and management announcements visible to parents.
# ==============================================================================
class ParentAnnouncementsAPIView(APIView):
    permission_classes = [IsParent]

    def get(self, request):
        qs = Notification.objects.filter(
            is_published=True,
            audience__in=[Notification.AUDIENCE_ALL, Notification.AUDIENCE_PARENTS],
        ).select_related('sender').order_by('-created_at')
        read_ids = set(
            NotificationRead.objects.filter(user=request.user).values_list('notification_id', flat=True)
        )
        return paginate_response(
            request,
            qs,
            NotificationSerializer,
            message='Announcements fetched successfully.',
            context={'request': request, 'read_ids': read_ids},
        )
