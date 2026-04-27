from rest_framework import serializers
from .models import Course, Semester, TeachingPlan, CourseOffering, TeachingDocument, CourseType, CourseStatus
from accounts.serializers import UserSerializer, ClassSerializer


class CourseSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    course_type_display = serializers.CharField(source='get_course_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    creator_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    
    class Meta:
        model = Course
        fields = [
            'id', 'name', 'code', 'department', 'department_name',
            'course_type', 'course_type_display', 'credits', 'total_hours',
            'theory_hours', 'practice_hours', 'experiment_hours',
            'description', 'syllabus', 'prerequisites', 'status', 'status_display',
            'created_by', 'creator_name', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class SemesterSerializer(serializers.ModelSerializer):
    class Meta:
        model = Semester
        fields = [
            'id', 'name', 'academic_year', 'semester_number',
            'start_date', 'end_date', 'enrollment_start', 'enrollment_end',
            'grade_submit_deadline', 'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class TeachingPlanSerializer(serializers.ModelSerializer):
    major_name = serializers.CharField(source='major.name', read_only=True)
    course_name = serializers.CharField(source='course.name', read_only=True)
    course_code = serializers.CharField(source='course.code', read_only=True)
    semester_name = serializers.CharField(source='semester.name', read_only=True)
    credits = serializers.DecimalField(source='course.credits', max_digits=3, decimal_places=1, read_only=True)
    
    class Meta:
        model = TeachingPlan
        fields = [
            'id', 'major', 'major_name', 'course', 'course_name', 'course_code',
            'semester', 'semester_name', 'recommended_grade', 'week_hours',
            'is_required', 'credits', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class CourseOfferingSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source='course.name', read_only=True)
    course_code = serializers.CharField(source='course.code', read_only=True)
    course_type_display = serializers.CharField(source='course.get_course_type_display', read_only=True)
    credits = serializers.DecimalField(source='course.credits', max_digits=3, decimal_places=1, read_only=True)
    semester_name = serializers.CharField(source='semester.name', read_only=True)
    teacher_name = serializers.CharField(source='teacher.get_full_name', read_only=True)
    available_slots = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)
    classes_info = ClassSerializer(source='classes', many=True, read_only=True)
    
    class Meta:
        model = CourseOffering
        fields = [
            'id', 'course', 'course_name', 'course_code', 'course_type_display', 'credits',
            'semester', 'semester_name', 'teacher', 'teacher_name',
            'classes', 'classes_info', 'section_number',
            'max_students', 'current_students', 'available_slots', 'is_full',
            'is_locked', 'notes', 'created_at', 'updated_at'
        ]
        read_only_fields = ['current_students', 'created_at', 'updated_at']


class CourseOfferingListSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source='course.name', read_only=True)
    course_code = serializers.CharField(source='course.code', read_only=True)
    credits = serializers.DecimalField(source='course.credits', max_digits=3, decimal_places=1, read_only=True)
    teacher_name = serializers.CharField(source='teacher.get_full_name', read_only=True)
    available_slots = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = CourseOffering
        fields = [
            'id', 'course_name', 'course_code', 'credits', 'teacher_name',
            'section_number', 'max_students', 'current_students', 'available_slots',
            'is_full', 'is_locked'
        ]


class TeachingDocumentSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    teacher_name = serializers.CharField(source='uploaded_by.get_full_name', read_only=True)
    document_type_display = serializers.CharField(source='get_document_type_display', read_only=True)
    
    class Meta:
        model = TeachingDocument
        fields = [
            'id', 'course_offering', 'course_name', 'document_type', 'document_type_display',
            'title', 'file', 'uploaded_by', 'teacher_name', 'description',
            'is_archived', 'created_at', 'updated_at'
        ]
        read_only_fields = ['uploaded_by', 'created_at', 'updated_at']
