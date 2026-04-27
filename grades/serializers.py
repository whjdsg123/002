from rest_framework import serializers
from .models import GradeRecord, GradeWeight, GradeArchive, GradeChangeRequest, GradeStatus, GradeType
from curriculum.serializers import CourseOfferingListSerializer
from accounts.serializers import UserSerializer


class GradeWeightSerializer(serializers.ModelSerializer):
    course_offering_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    creator_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    
    class Meta:
        model = GradeWeight
        fields = [
            'id', 'course_offering', 'course_offering_name',
            'usual_weight', 'midterm_weight', 'final_weight',
            'practice_weight', 'experiment_weight',
            'created_by', 'creator_name', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_by', 'created_at', 'updated_at']


class GradeRecordSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.get_full_name', read_only=True)
    student_id = serializers.CharField(source='student.student_id', read_only=True)
    course_offering_info = CourseOfferingListSerializer(source='course_offering', read_only=True)
    course_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    teacher_name = serializers.CharField(source='course_offering.teacher.get_full_name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    grade_type_display = serializers.CharField(source='get_grade_type_display', read_only=True)
    submitted_by_name = serializers.CharField(source='submitted_by.get_full_name', read_only=True, allow_null=True)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True, allow_null=True)
    archived_by_name = serializers.CharField(source='archived_by.get_full_name', read_only=True, allow_null=True)
    
    class Meta:
        model = GradeRecord
        fields = [
            'id', 'enrollment', 'course_offering', 'course_offering_info',
            'course_name', 'teacher_name', 'student', 'student_name', 'student_id',
            'grade_type', 'grade_type_display',
            'usual_score', 'midterm_score', 'final_score',
            'practice_score', 'experiment_score', 'total_score',
            'grade_points', 'is_pass', 'status', 'status_display',
            'submitted_by', 'submitted_by_name', 'submitted_at',
            'approved_by', 'approved_by_name', 'approved_at',
            'archived_by', 'archived_by_name', 'archived_at',
            'reject_reason', 'remarks', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'student', 'total_score', 'grade_points', 'is_pass',
            'status', 'submitted_by', 'submitted_at',
            'approved_by', 'approved_at', 'archived_by', 'archived_at',
            'created_at', 'updated_at'
        ]


class GradeRecordListSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.get_full_name', read_only=True)
    student_id = serializers.CharField(source='student.student_id', read_only=True)
    class_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = GradeRecord
        fields = [
            'id', 'student', 'student_name', 'student_id', 'class_name',
            'usual_score', 'midterm_score', 'final_score',
            'practice_score', 'experiment_score', 'total_score',
            'grade_points', 'is_pass', 'status', 'status_display'
        ]
    
    def get_class_name(self, obj):
        enrollment = getattr(obj, 'enrollment', None)
        if enrollment and enrollment.student_class:
            return enrollment.student_class.name
        return None


class GradeRecordInputSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradeRecord
        fields = [
            'id', 'usual_score', 'midterm_score', 'final_score',
            'practice_score', 'experiment_score', 'remarks'
        ]


class GradeArchiveSerializer(serializers.ModelSerializer):
    semester_name = serializers.CharField(source='semester.name', read_only=True)
    course_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    archived_by_name = serializers.CharField(source='archived_by.get_full_name', read_only=True, allow_null=True)
    
    class Meta:
        model = GradeArchive
        fields = [
            'id', 'semester', 'semester_name', 'course_offering', 'course_name',
            'archive_file', 'grade_count', 'archived_by', 'archived_by_name',
            'description', 'created_at'
        ]
        read_only_fields = ['grade_count', 'archived_by', 'created_at']


class GradeChangeRequestSerializer(serializers.ModelSerializer):
    grade_record_info = GradeRecordListSerializer(source='grade_record', read_only=True)
    student_name = serializers.CharField(source='grade_record.student.get_full_name', read_only=True)
    course_name = serializers.CharField(source='grade_record.course_offering.course.name', read_only=True)
    requester_name = serializers.CharField(source='requested_by.get_full_name', read_only=True)
    processed_by_name = serializers.CharField(source='processed_by.get_full_name', read_only=True, allow_null=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = GradeChangeRequest
        fields = [
            'id', 'grade_record', 'grade_record_info', 'student_name', 'course_name',
            'original_usual_score', 'original_midterm_score', 'original_final_score',
            'original_total_score', 'new_usual_score', 'new_midterm_score',
            'new_final_score', 'new_total_score', 'reason',
            'requested_by', 'requester_name', 'status', 'status_display',
            'processed_by', 'processed_by_name', 'processed_at', 'reject_reason', 'created_at'
        ]
        read_only_fields = [
            'original_usual_score', 'original_midterm_score', 'original_final_score',
            'original_total_score', 'requested_by', 'status', 'processed_by',
            'processed_at', 'created_at'
        ]


class GradeImportSerializer(serializers.Serializer):
    course_offering_id = serializers.IntegerField(required=True)
    grade_type = serializers.ChoiceField(choices=GradeType.choices, default=GradeType.NORMAL)
    data = serializers.ListField(child=serializers.DictField())


class GradeExportSerializer(serializers.Serializer):
    course_offering_id = serializers.IntegerField(required=True)
    export_format = serializers.ChoiceField(choices=['excel', 'csv'], default='excel')
