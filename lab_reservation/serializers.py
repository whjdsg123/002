from rest_framework import serializers
from .models import Lab, LabTimeSlot, Reservation, ReservationParticipant, LabEquipment, MaintenanceRecord, LabType, ReservationStatus, CheckInStatus
from accounts.serializers import UserSerializer


class LabSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='department.name', read_only=True)
    manager_name = serializers.CharField(source='manager.get_full_name', read_only=True)
    lab_type_display = serializers.CharField(source='get_lab_type_display', read_only=True)
    full_location = serializers.CharField(read_only=True)
    
    class Meta:
        model = Lab
        fields = [
            'id', 'name', 'code', 'building', 'floor', 'room_number', 'full_location',
            'lab_type', 'lab_type_display', 'department', 'department_name',
            'manager', 'manager_name', 'capacity', 'computer_count',
            'has_projector', 'has_whiteboard', 'has_computer', 'has_sound_system',
            'requires_approval', 'approval_level', 'is_active', 'description',
            'equipment_list', 'safety_rules', 'qr_code', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class LabListSerializer(serializers.ModelSerializer):
    lab_type_display = serializers.CharField(source='get_lab_type_display', read_only=True)
    full_location = serializers.CharField(read_only=True)
    manager_name = serializers.CharField(source='manager.get_full_name', read_only=True)
    
    class Meta:
        model = Lab
        fields = [
            'id', 'name', 'code', 'full_location', 'lab_type', 'lab_type_display',
            'capacity', 'manager_name', 'is_active'
        ]


class LabTimeSlotSerializer(serializers.ModelSerializer):
    lab_name = serializers.CharField(source='lab.name', read_only=True)
    day_display = serializers.CharField(source='get_day_of_week_display', read_only=True)
    
    class Meta:
        model = LabTimeSlot
        fields = [
            'id', 'lab', 'lab_name', 'day_of_week', 'day_display',
            'start_time', 'end_time', 'is_available'
        ]


class ReservationParticipantSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source='user.get_full_name', read_only=True)
    check_in_status_display = serializers.CharField(source='get_check_in_status_display', read_only=True)
    
    class Meta:
        model = ReservationParticipant
        fields = [
            'id', 'user', 'user_name', 'check_in_status', 'check_in_status_display',
            'check_in_time', 'check_out_time'
        ]
        read_only_fields = ['check_in_status', 'check_in_time', 'check_out_time']


class ReservationSerializer(serializers.ModelSerializer):
    lab_info = LabListSerializer(source='lab', read_only=True)
    lab_name = serializers.CharField(source='lab.name', read_only=True)
    requester_name = serializers.CharField(source='requester.get_full_name', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True, allow_null=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    check_in_status_display = serializers.CharField(source='get_check_in_status_display', read_only=True)
    participants = ReservationParticipantSerializer(many=True, read_only=True)
    actual_duration_display = serializers.SerializerMethodField()
    
    class Meta:
        model = Reservation
        fields = [
            'id', 'lab', 'lab_info', 'lab_name', 'requester', 'requester_name',
            'purpose', 'expected_people', 'description',
            'date', 'start_time', 'end_time',
            'status', 'status_display',
            'check_in_status', 'check_in_status_display',
            'check_in_time', 'check_out_time', 'actual_duration', 'actual_duration_display',
            'approved_by', 'approved_by_name', 'approved_at', 'reject_reason',
            'participants', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'requester', 'status', 'check_in_status', 'check_in_time',
            'check_out_time', 'actual_duration', 'approved_by', 'approved_at',
            'created_at', 'updated_at'
        ]
    
    def get_actual_duration_display(self, obj):
        if obj.actual_duration:
            total_seconds = int(obj.actual_duration.total_seconds())
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            return f'{hours}小时{minutes}分钟'
        return None


class ReservationListSerializer(serializers.ModelSerializer):
    lab_name = serializers.CharField(source='lab.name', read_only=True)
    requester_name = serializers.CharField(source='requester.get_full_name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    check_in_status_display = serializers.CharField(source='get_check_in_status_display', read_only=True)
    
    class Meta:
        model = Reservation
        fields = [
            'id', 'lab_name', 'requester_name', 'purpose', 'date',
            'start_time', 'end_time', 'status', 'status_display',
            'check_in_status', 'check_in_status_display', 'created_at'
        ]


class ReservationCreateSerializer(serializers.ModelSerializer):
    participant_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False
    )
    
    class Meta:
        model = Reservation
        fields = [
            'lab', 'purpose', 'expected_people', 'description',
            'date', 'start_time', 'end_time', 'participant_ids'
        ]


class LabEquipmentSerializer(serializers.ModelSerializer):
    lab_name = serializers.CharField(source='lab.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = LabEquipment
        fields = [
            'id', 'lab', 'lab_name', 'name', 'model', 'serial_number',
            'quantity', 'status', 'status_display', 'description',
            'purchase_date', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class MaintenanceRecordSerializer(serializers.ModelSerializer):
    lab_name = serializers.CharField(source='lab.name', read_only=True)
    equipment_name = serializers.CharField(source='equipment.name', read_only=True, allow_null=True)
    maintenance_type_display = serializers.CharField(source='get_maintenance_type_display', read_only=True)
    
    class Meta:
        model = MaintenanceRecord
        fields = [
            'id', 'lab', 'lab_name', 'equipment', 'equipment_name',
            'maintenance_type', 'maintenance_type_display', 'description',
            'technician', 'start_date', 'end_date', 'cost', 'notes',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class CheckInSerializer(serializers.Serializer):
    reservation_id = serializers.IntegerField(required=True)
    user_id = serializers.IntegerField(required=False, allow_null=True)


class CheckOutSerializer(serializers.Serializer):
    reservation_id = serializers.IntegerField(required=True)
