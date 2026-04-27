from rest_framework import serializers
from .models import Enrollment, EnrollmentCart, DropRequest, CourseSelectionWindow, EnrollmentStatus
from curriculum.serializers import CourseOfferingListSerializer
from accounts.serializers import UserSerializer


class EnrollmentSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.get_full_name', read_only=True)
    student_id = serializers.CharField(source='student.student_id', read_only=True)
    course_offering_info = CourseOfferingListSerializer(source='course_offering', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    class_name = serializers.CharField(source='student_class.name', read_only=True, allow_null=True)
    
    class Meta:
        model = Enrollment
        fields = [
            'id', 'student', 'student_name', 'student_id', 'course_offering', 'course_offering_info',
            'student_class', 'class_name', 'status', 'status_display',
            'grade', 'grade_points', 'is_archived', 'enrolled_at', 'updated_at'
        ]
        read_only_fields = ['student', 'grade', 'grade_points', 'is_archived', 'enrolled_at', 'updated_at']


class EnrollmentListSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    course_code = serializers.CharField(source='course_offering.course.code', read_only=True)
    teacher_name = serializers.CharField(source='course_offering.teacher.get_full_name', read_only=True)
    credits = serializers.DecimalField(source='course_offering.course.credits', max_digits=3, decimal_places=1, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = Enrollment
        fields = [
            'id', 'course_name', 'course_code', 'teacher_name', 'credits',
            'status', 'status_display', 'grade', 'grade_points', 'enrolled_at'
        ]


class EnrollmentCartSerializer(serializers.ModelSerializer):
    course_offering_info = CourseOfferingListSerializer(source='course_offering', read_only=True)
    course_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    course_code = serializers.CharField(source='course_offering.course.code', read_only=True)
    teacher_name = serializers.CharField(source='course_offering.teacher.get_full_name', read_only=True)
    credits = serializers.DecimalField(source='course_offering.course.credits', max_digits=3, decimal_places=1, read_only=True)
    available_slots = serializers.IntegerField(source='course_offering.available_slots', read_only=True)
    
    class Meta:
        model = EnrollmentCart
        fields = [
            'id', 'course_offering', 'course_offering_info', 'course_name',
            'course_code', 'teacher_name', 'credits', 'available_slots', 'added_at'
        ]
        read_only_fields = ['added_at']


class EnrollmentCartCreateSerializer(serializers.Serializer):
    course_offering_id = serializers.IntegerField(required=True)


class DropRequestSerializer(serializers.ModelSerializer):
    enrollment_info = EnrollmentListSerializer(source='enrollment', read_only=True)
    student_name = serializers.CharField(source='student.get_full_name', read_only=True)
    course_name = serializers.CharField(source='enrollment.course_offering.course.name', read_only=True)
    processed_by_name = serializers.CharField(source='processed_by.get_full_name', read_only=True, allow_null=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = DropRequest
        fields = [
            'id', 'enrollment', 'enrollment_info', 'student_name', 'course_name',
            'reason', 'status', 'status_display', 'processed_by', 'processed_by_name',
            'processed_at', 'reject_reason', 'created_at'
        ]
        read_only_fields = ['student', 'status', 'processed_by', 'processed_at', 'created_at']


class CourseSelectionWindowSerializer(serializers.ModelSerializer):
    semester_name = serializers.CharField(source='semester.name', read_only=True)
    
    class Meta:
        model = CourseSelectionWindow
        fields = [
            'id', 'semester', 'semester_name', 'name', 'start_time',
            'end_time', 'description', 'is_active'
        ]


class EnrollmentCheckSerializer(serializers.Serializer):
    course_offering_id = serializers.IntegerField(required=True)


class BatchEnrollmentSerializer(serializers.Serializer):
    course_offering_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=True
    )
