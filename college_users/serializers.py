"""DRF serializers for College Connect - Stage 2 mobile APIs."""

from decimal import Decimal
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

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
    StudentSkill,
    Subject,
    TeacherBookReview,
    TeacherMessage,
)


class UserBasicSerializer(serializers.ModelSerializer):
    """Compact user representation returned in login/me/nested payloads."""

    role_name = serializers.CharField(source='get_role_display', read_only=True)
    full_name = serializers.CharField(source='display_name', read_only=True)
    profile_picture_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'full_name',
            'role',
            'role_name',
            'phone',
            'profile_picture_url',
            'is_active',
        ]

    def get_profile_picture_url(self, obj):
        if obj.profile_picture:
            request = self.context.get('request')
            return request.build_absolute_uri(obj.profile_picture.url) if request else obj.profile_picture.url
        return None


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, error_messages={'blank': 'Username is required.'})
    password = serializers.CharField(required=True, write_only=True, error_messages={'blank': 'Password is required.'})


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(required=True, write_only=True)
    new_password = serializers.CharField(required=True, write_only=True)
    confirm_password = serializers.CharField(required=True, write_only=True)

    def validate(self, attrs):
        user = self.context['request'].user
        if not user.check_password(attrs['current_password']):
            raise serializers.ValidationError({'current_password': 'Current password is incorrect.'})
        if attrs['new_password'] != attrs['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'Passwords do not match.'})
        if attrs['current_password'] == attrs['new_password']:
            raise serializers.ValidationError({'new_password': 'New password must be different from current password.'})
        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'new_password': list(exc.messages)})
        return attrs


class NotificationSerializer(serializers.ModelSerializer):
    notification_type_display = serializers.CharField(source='get_notification_type_display', read_only=True)
    audience_display = serializers.CharField(source='get_audience_display', read_only=True)
    sender_name = serializers.CharField(source='sender.display_name', read_only=True, default='System')
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            'id',
            'title',
            'message',
            'notification_type',
            'notification_type_display',
            'audience',
            'audience_display',
            'sender_name',
            'is_urgent',
            'is_read',
            'created_at',
        ]

    def get_is_read(self, obj):
        read_ids = self.context.get('read_ids', set())
        return obj.id in read_ids


class BookListSerializer(serializers.ModelSerializer):
    average_rating = serializers.FloatField(read_only=True)
    review_count = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = [
            'id',
            'title',
            'author',
            'isbn',
            'category',
            'publisher',
            'total_copies',
            'available_copies',
            'is_available',
            'shelf_location',
            'average_rating',
            'review_count',
        ]

    def get_review_count(self, obj):
        return obj.reviews.count() + obj.teacher_reviews.count()


class BookReviewItemSerializer(serializers.Serializer):
    """Unified read serializer for student and teacher book reviews."""

    id = serializers.IntegerField()
    reviewer_name = serializers.CharField()
    reviewer_role = serializers.CharField()
    rating = serializers.IntegerField()
    comment = serializers.CharField()
    created_at = serializers.DateTimeField()


class BookReviewCreateSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(min_length=3, max_length=2000)


class StudentProfileSerializer(serializers.ModelSerializer):
    user = UserBasicSerializer(read_only=True)
    full_name = serializers.CharField(source='user.display_name', read_only=True)
    email = serializers.CharField(source='user.email', read_only=True)
    phone = serializers.CharField(source='user.phone', read_only=True)

    class Meta:
        model = StudentProfile
        fields = [
            'id',
            'roll_number',
            'full_name',
            'email',
            'phone',
            'department',
            'semester',
            'batch',
            'date_of_birth',
            'guardian_phone',
            'user',
        ]


class StudentProfileUpdateSerializer(serializers.Serializer):
    """Students may edit phone and profile_picture only."""

    phone = serializers.CharField(required=False, allow_blank=True, max_length=20)
    profile_picture = serializers.ImageField(required=False, allow_null=True)

    def validate_phone(self, value):
        value = value.strip()
        if value and len(value) < 7:
            raise serializers.ValidationError('Enter a valid phone number.')
        return value

    def validate_profile_picture(self, value):
        if value and value.size > 3 * 1024 * 1024:
            raise serializers.ValidationError('Profile photo must be 3 MB or smaller.')
        return value


class TeacherProfileSerializer(serializers.ModelSerializer):
    user = UserBasicSerializer(read_only=True)
    full_name = serializers.CharField(source='user.display_name', read_only=True)
    email = serializers.CharField(source='user.email', read_only=True)
    phone = serializers.CharField(source='user.phone', read_only=True)

    class Meta:
        model = TeacherProfile
        fields = [
            'id',
            'employee_id',
            'full_name',
            'email',
            'phone',
            'department',
            'designation',
            'qualification',
            'joining_date',
            'user',
        ]


class SubjectSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(source='teacher.user.display_name', read_only=True, default=None)

    class Meta:
        model = Subject
        fields = ['id', 'name', 'code', 'teacher', 'teacher_name']


class ExamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Exam
        fields = ['id', 'name', 'date', 'maximum_marks']


class MarkSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.user.display_name', read_only=True)
    roll_number = serializers.CharField(source='student.roll_number', read_only=True)
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    subject_code = serializers.CharField(source='subject.code', read_only=True)
    exam_name = serializers.CharField(source='exam.name', read_only=True)
    exam_date = serializers.DateField(source='exam.date', read_only=True)
    maximum_marks = serializers.IntegerField(source='exam.maximum_marks', read_only=True)
    entered_by_name = serializers.CharField(source='entered_by.display_name', read_only=True, default=None)

    class Meta:
        model = Mark
        fields = [
            'id',
            'student',
            'student_name',
            'roll_number',
            'subject',
            'subject_name',
            'subject_code',
            'exam',
            'exam_name',
            'exam_date',
            'maximum_marks',
            'marks_obtained',
            'entered_by',
            'entered_by_name',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['entered_by', 'created_at', 'updated_at']

    def validate(self, attrs):
        exam = attrs.get('exam') or getattr(self.instance, 'exam', None)
        marks_obtained = attrs.get('marks_obtained')
        if marks_obtained is not None:
            if marks_obtained < Decimal('0.00'):
                raise serializers.ValidationError({'marks_obtained': 'Marks cannot be negative.'})
            if exam and marks_obtained > exam.maximum_marks:
                raise serializers.ValidationError({
                    'marks_obtained': f'Marks cannot exceed maximum marks ({exam.maximum_marks}).'
                })

        student = attrs.get('student') or getattr(self.instance, 'student', None)
        subject = attrs.get('subject') or getattr(self.instance, 'subject', None)
        if student and subject and exam:
            qs = Mark.objects.filter(student=student, subject=subject, exam=exam)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError('Marks already entered for this student, subject, and exam.')
        return attrs


class AttendanceSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.user.display_name', read_only=True)
    roll_number = serializers.CharField(source='student.roll_number', read_only=True)
    marked_by_name = serializers.CharField(source='marked_by.display_name', read_only=True, default=None)

    class Meta:
        model = Attendance
        fields = [
            'id',
            'student',
            'student_name',
            'roll_number',
            'date',
            'status',
            'marked_by',
            'marked_by_name',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['student', 'date', 'marked_by', 'created_at', 'updated_at']


class AttendanceRecordItemSerializer(serializers.Serializer):
    student_id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Attendance.STATUS_CHOICES)


class BulkAttendanceSerializer(serializers.Serializer):
    date = serializers.DateField()
    records = AttendanceRecordItemSerializer(many=True, allow_empty=False)


class StudentSkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentSkill
        fields = ['id', 'skill_name', 'level', 'description', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class EventSerializer(serializers.ModelSerializer):
    already_applied = serializers.SerializerMethodField()
    registration_status = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            'id',
            'title',
            'description',
            'event_date',
            'event_time',
            'venue',
            'organizer',
            'max_participants',
            'is_published',
            'already_applied',
            'registration_status',
        ]

    def get_already_applied(self, obj):
        reg_map = self.context.get('reg_map', {})
        return obj.id in reg_map

    def get_registration_status(self, obj):
        reg_map = self.context.get('reg_map', {})
        return reg_map.get(obj.id)


class EventRegistrationSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source='event.title', read_only=True)
    event_date = serializers.DateField(source='event.event_date', read_only=True)
    venue = serializers.CharField(source='event.venue', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = EventRegistration
        fields = [
            'id',
            'event',
            'event_title',
            'event_date',
            'venue',
            'status',
            'status_display',
            'remarks',
            'applied_at',
            'reviewed_at',
        ]


class TeacherMessageSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(source='teacher.user.display_name', read_only=True)
    student_ids = serializers.ListField(
        child=serializers.IntegerField(),
        write_only=True,
        allow_empty=False,
    )
    recipients = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = TeacherMessage
        fields = [
            'id',
            'teacher',
            'teacher_name',
            'subject',
            'body',
            'student_ids',
            'recipients',
            'created_at',
        ]
        read_only_fields = ['teacher', 'created_at']

    def get_recipients(self, obj):
        return [
            {'id': s.id, 'roll_number': s.roll_number, 'name': s.user.display_name}
            for s in obj.students.all()
        ]


class PTAMeetingSerializer(serializers.ModelSerializer):
    class Meta:
        model = PTAMeeting
        fields = [
            'id',
            'title',
            'description',
            'meeting_date',
            'meeting_time',
            'venue',
            'target_department',
            'is_published',
            'parents_notified',
            'created_at',
        ]
