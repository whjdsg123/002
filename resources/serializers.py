from rest_framework import serializers
from .models import Room, TimeSlot, Schedule, RoomLock, ScheduleChange, RoomType
from curriculum.serializers import CourseOfferingSerializer
from accounts.serializers import UserSerializer


class TimeSlotSerializer(serializers.ModelSerializer):
    day_display = serializers.CharField(source='get_day_of_week_display', read_only=True)
    
    class Meta:
        model = TimeSlot
        fields = ['id', 'day_of_week', 'day_display', 'period', 'start_time', 'end_time', 'description']


class RoomSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    manager_name = serializers.CharField(source='manager.get_full_name', read_only=True)
    room_type_display = serializers.CharField(source='get_room_type_display', read_only=True)
    full_location = serializers.CharField(read_only=True)
    
    class Meta:
        model = Room
        fields = [
            'id', 'name', 'code', 'building', 'floor', 'room_number', 'full_location',
            'room_type', 'room_type_display', 'department', 'department_name',
            'manager', 'manager_name', 'capacity', 'computer_count',
            'has_projector', 'has_whiteboard', 'has_computer', 'has_sound_system',
            'requires_approval', 'approval_level', 'is_active', 'description',
            'equipment_list', 'safety_rules', 'qr_code', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class RoomListSerializer(serializers.ModelSerializer):
    room_type_display = serializers.CharField(source='get_room_type_display', read_only=True)
    full_location = serializers.CharField(read_only=True)
    
    class Meta:
        model = Room
        fields = [
            'id', 'name', 'code', 'full_location', 'room_type', 'room_type_display',
            'capacity', 'is_active'
        ]


class ScheduleSerializer(serializers.ModelSerializer):
    course_offering_info = CourseOfferingSerializer(source='course_offering', read_only=True)
    room_info = RoomListSerializer(source='room', read_only=True)
    time_slot_info = TimeSlotSerializer(source='time_slot', read_only=True)
    week_pattern_display = serializers.CharField(source='get_week_pattern_display', read_only=True)
    locked_by_name = serializers.CharField(source='locked_by.get_full_name', read_only=True)
    
    class Meta:
        model = Schedule
        fields = [
            'id', 'course_offering', 'course_offering_info', 'room', 'room_info',
            'time_slot', 'time_slot_info', 'start_week', 'end_week',
            'week_pattern', 'week_pattern_display', 'is_locked', 'locked_by',
            'locked_by_name', 'locked_at', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class ScheduleListSerializer(serializers.ModelSerializer):
    course_name = serializers.CharField(source='course_offering.course.name', read_only=True)
    course_code = serializers.CharField(source='course_offering.course.code', read_only=True)
    teacher_name = serializers.CharField(source='course_offering.teacher.get_full_name', read_only=True)
    room_name = serializers.CharField(source='room.full_name', read_only=True)
    time_slot_display = serializers.SerializerMethodField()
    week_pattern_display = serializers.CharField(source='get_week_pattern_display', read_only=True)
    
    class Meta:
        model = Schedule
        fields = [
            'id', 'course_name', 'course_code', 'teacher_name', 'room_name',
            'time_slot_display', 'start_week', 'end_week', 'week_pattern_display', 'is_locked'
        ]
    
    def get_time_slot_display(self, obj):
        return str(obj.time_slot)


class RoomLockSerializer(serializers.ModelSerializer):
    room_name = serializers.CharField(source='room.full_name', read_only=True)
    time_slot_display = serializers.SerializerMethodField()
    semester_name = serializers.CharField(source='semester.name', read_only=True)
    locked_by_name = serializers.CharField(source='locked_by.get_full_name', read_only=True)
    week_pattern_display = serializers.CharField(source='get_week_pattern_display', read_only=True)
    
    class Meta:
        model = RoomLock
        fields = [
            'id', 'room', 'room_name', 'time_slot', 'time_slot_display',
            'semester', 'semester_name', 'start_week', 'end_week',
            'week_pattern', 'week_pattern_display', 'reason', 'locked_by',
            'locked_by_name', 'is_active', 'created_at', 'updated_at'
        ]
        read_only_fields = ['locked_by', 'created_at', 'updated_at']
    
    def get_time_slot_display(self, obj):
        return str(obj.time_slot)


class ScheduleChangeSerializer(serializers.ModelSerializer):
    schedule_info = ScheduleListSerializer(source='schedule', read_only=True)
    course_name = serializers.CharField(source='schedule.course_offering.course.name', read_only=True)
    teacher_name = serializers.CharField(source='schedule.course_offering.teacher.get_full_name', read_only=True)
    requester_name = serializers.CharField(source='requested_by.get_full_name', read_only=True)
    processed_by_name = serializers.CharField(source='processed_by.get_full_name', read_only=True)
    new_room_name = serializers.CharField(source='new_room.full_name', read_only=True, allow_null=True)
    new_time_slot_display = serializers.SerializerMethodField()
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    change_type_display = serializers.CharField(source='get_change_type_display', read_only=True)
    
    class Meta:
        model = ScheduleChange
        fields = [
            'id', 'schedule', 'schedule_info', 'course_name', 'teacher_name',
            'change_type', 'change_type_display', 'new_room', 'new_room_name',
            'new_time_slot', 'new_time_slot_display', 'new_start_week', 'new_end_week',
            'new_week_pattern', 'reason', 'requested_by', 'requester_name',
            'status', 'status_display', 'processed_by', 'processed_by_name',
            'processed_at', 'reject_reason', 'created_at', 'updated_at'
        ]
        read_only_fields = ['requested_by', 'status', 'processed_by', 'processed_at', 'created_at', 'updated_at']
    
    def get_new_time_slot_display(self, obj):
        return str(obj.new_time_slot) if obj.new_time_slot else None
