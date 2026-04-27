from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from .models import Room, TimeSlot, Schedule, RoomLock, ScheduleChange, RoomType
from .serializers import (
    RoomSerializer, RoomListSerializer, TimeSlotSerializer,
    ScheduleSerializer, ScheduleListSerializer, RoomLockSerializer,
    ScheduleChangeSerializer
)
from core.permissions import IsAdmin, IsAdminOrStaff, IsAdminOrTeacher


class TimeSlotViewSet(viewsets.ModelViewSet):
    queryset = TimeSlot.objects.all()
    serializer_class = TimeSlotSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['day_of_week']
    ordering_fields = ['day_of_week', 'period']

    @action(detail=False, methods=['get'])
    def by_day(self, request):
        day = request.query_params.get('day')
        if day:
            slots = TimeSlot.objects.filter(day_of_week=day).order_by('period')
        else:
            slots = TimeSlot.objects.all().order_by('day_of_week', 'period')
        serializer = self.get_serializer(slots, many=True)
        return Response(serializer.data)


class RoomViewSet(viewsets.ModelViewSet):
    queryset = Room.objects.select_related('department', 'manager').all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['room_type', 'department', 'is_active']
    search_fields = ['name', 'code', 'building', 'room_number']
    ordering_fields = ['building', 'room_number', 'capacity']

    def get_serializer_class(self):
        if self.action in ['list']:
            return RoomListSerializer
        return RoomSerializer

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAdminOrStaff()]
        return [permissions.IsAuthenticated()]

    @action(detail=False, methods=['get'])
    def available(self, request):
        from core.utils import RoomResourceManager
        
        date_str = request.query_params.get('date')
        start_time_str = request.query_params.get('start_time')
        end_time_str = request.query_params.get('end_time')
        room_type = request.query_params.get('room_type')
        capacity = request.query_params.get('capacity')
        department_id = request.query_params.get('department')
        
        if not all([date_str, start_time_str, end_time_str]):
            return Response(
                {'error': '请提供日期、开始时间和结束时间'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            from datetime import datetime, time
            date = datetime.strptime(date_str, '%Y-%m-%d').date()
            start_time = datetime.strptime(start_time_str, '%H:%M').time()
            end_time = datetime.strptime(end_time_str, '%H:%M').time()
        except ValueError:
            return Response(
                {'error': '日期或时间格式错误'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        rooms = RoomResourceManager.get_available_rooms(
            date=date,
            start_time=start_time,
            end_time=end_time,
            room_type=room_type,
            capacity=int(capacity) if capacity else None,
            department=department_id
        )
        
        serializer = RoomListSerializer(rooms, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def schedule(self, request, pk=None):
        room = self.get_object()
        week = request.query_params.get('week')
        
        schedules = Schedule.objects.filter(room=room).select_related(
            'course_offering', 'course_offering__course', 'course_offering__teacher',
            'time_slot'
        )
        
        if week:
            try:
                week_num = int(week)
                schedules = schedules.filter(
                    start_week__lte=week_num,
                    end_week__gte=week_num
                )
            except ValueError:
                pass
        
        serializer = ScheduleListSerializer(schedules, many=True)
        return Response(serializer.data)


class ScheduleViewSet(viewsets.ModelViewSet):
    queryset = Schedule.objects.select_related(
        'course_offering', 'course_offering__course', 'course_offering__teacher',
        'room', 'time_slot', 'locked_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    serializer_class = ScheduleSerializer
    filterset_fields = ['course_offering', 'room', 'time_slot', 'is_locked']
    search_fields = ['course_offering__course__name', 'course_offering__course__code']
    ordering_fields = ['time_slot__day_of_week', 'time_slot__period', 'start_week']

    def get_serializer_class(self):
        if self.action in ['list']:
            return ScheduleListSerializer
        return ScheduleSerializer

    def perform_create(self, serializer):
        schedule = serializer.save()
        
        conflict_details = schedule.get_conflict_details(exclude_self=True)
        if conflict_details['has_room_conflict'] or conflict_details['has_teacher_conflict']:
            schedule.delete()
            error_msg = '排课冲突: '
            if conflict_details['has_room_conflict']:
                error_msg += f'教室冲突 ({len(conflict_details["room_conflicts"])} 个), '
            if conflict_details['has_teacher_conflict']:
                error_msg += f'教师时间冲突 ({len(conflict_details["teacher_conflicts"])} 个), '
            error_msg = error_msg.rstrip(', ')
            return Response(
                {'error': error_msg, 'conflict_details': conflict_details},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=True, methods=['post'])
    def check_conflict(self, request, pk=None):
        schedule = self.get_object()
        
        conflict_details = schedule.get_conflict_details(exclude_self=True)
        has_conflict = conflict_details['has_room_conflict'] or conflict_details['has_teacher_conflict']
        
        return Response({
            'has_conflict': has_conflict,
            'has_room_conflict': conflict_details['has_room_conflict'],
            'has_teacher_conflict': conflict_details['has_teacher_conflict'],
            'room_conflicts': conflict_details['room_conflicts'],
            'teacher_conflicts': conflict_details['teacher_conflicts']
        })

    @action(detail=True, methods=['post'])
    def lock(self, request, pk=None):
        schedule = self.get_object()
        if schedule.is_locked:
            return Response(
                {'error': '排课已锁定'},
                status=status.HTTP_400_BAD_REQUEST
            )
        schedule.is_locked = True
        schedule.locked_by = request.user
        schedule.locked_at = timezone.now()
        schedule.save()
        return Response({'message': '排课已锁定'})

    @action(detail=True, methods=['post'])
    def unlock(self, request, pk=None):
        schedule = self.get_object()
        if not schedule.is_locked:
            return Response(
                {'error': '排课未锁定'},
                status=status.HTTP_400_BAD_REQUEST
            )
        schedule.is_locked = False
        schedule.locked_by = None
        schedule.locked_at = None
        schedule.save()
        return Response({'message': '排课已解锁'})

    @action(detail=False, methods=['get'])
    def my_schedules(self, request):
        if not request.user.is_teacher:
            return Response(
                {'error': '只有教师可以查看自己的排课'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        schedules = Schedule.objects.filter(
            course_offering__teacher=request.user
        ).select_related(
            'course_offering', 'course_offering__course', 'room', 'time_slot'
        )
        
        serializer = ScheduleListSerializer(schedules, many=True)
        return Response(serializer.data)


class RoomLockViewSet(viewsets.ModelViewSet):
    queryset = RoomLock.objects.select_related(
        'room', 'time_slot', 'semester', 'locked_by'
    ).all()
    serializer_class = RoomLockSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['room', 'semester', 'is_active']
    ordering_fields = ['-created_at']

    def perform_create(self, serializer):
        serializer.save(locked_by=self.request.user)

    @action(detail=True, methods=['post'])
    def deactivate(self, request, pk=None):
        lock = self.get_object()
        lock.is_active = False
        lock.save()
        return Response({'message': '教室锁定已取消'})


class ScheduleChangeViewSet(viewsets.ModelViewSet):
    queryset = ScheduleChange.objects.select_related(
        'schedule', 'schedule__course_offering', 'schedule__course_offering__course',
        'schedule__room', 'schedule__time_slot', 'new_room', 'new_time_slot',
        'requested_by', 'processed_by'
    ).all()
    serializer_class = ScheduleChangeSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['schedule', 'status', 'change_type']
    ordering_fields = ['-created_at']

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_teacher:
            queryset = queryset.filter(
                Q(requested_by=user) |
                Q(schedule__course_offering__teacher=user)
            )
        elif not (user.is_admin or user.is_staff_user):
            queryset = queryset.filter(requested_by=user)
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(requested_by=self.request.user, status='pending')

    @action(detail=False, methods=['get'])
    def my_requests(self, request):
        requests = ScheduleChange.objects.filter(
            requested_by=request.user
        ).select_related('schedule', 'schedule__course_offering')
        serializer = self.get_serializer(requests, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def pending(self, request):
        if not (request.user.is_admin or request.user.is_staff_user):
            return Response(
                {'error': '只有管理员或教务人员可以查看待审批调课申请'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        requests = ScheduleChange.objects.filter(
            status='pending'
        ).select_related('schedule', 'schedule__course_offering')
        serializer = self.get_serializer(requests, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def check_availability(self, request, pk=None):
        change_request = self.get_object()
        
        is_available, room_conflicts, teacher_conflicts = change_request.check_resource_availability()
        
        all_conflicts = room_conflicts + teacher_conflicts
        
        return Response({
            'is_available': is_available,
            'room_conflicts': room_conflicts,
            'teacher_conflicts': teacher_conflicts,
            'all_conflicts': all_conflicts
        })

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        if not (request.user.is_admin or request.user.is_staff_user):
            return Response(
                {'error': '只有管理员或教务人员可以审批调课申请'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        change_request = self.get_object()
        
        if change_request.status != 'pending':
            return Response(
                {'error': '只有待审批状态的申请可以处理'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        is_available, room_conflicts, teacher_conflicts = change_request.check_resource_availability()
        if not is_available:
            all_conflicts = room_conflicts + teacher_conflicts
            return Response(
                {'error': '资源不可用', 'room_conflicts': room_conflicts, 'teacher_conflicts': teacher_conflicts, 'all_conflicts': all_conflicts},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        with transaction.atomic():
            if change_request.change_type == 'cancel':
                schedule = change_request.schedule
                schedule.delete()
            else:
                schedule = change_request.schedule
                
                if change_request.new_room:
                    schedule.room = change_request.new_room
                if change_request.new_time_slot:
                    schedule.time_slot = change_request.new_time_slot
                if change_request.new_start_week:
                    schedule.start_week = change_request.new_start_week
                if change_request.new_end_week:
                    schedule.end_week = change_request.new_end_week
                if change_request.new_week_pattern:
                    schedule.week_pattern = change_request.new_week_pattern
                
                schedule.save()
            
            change_request.status = 'approved'
            change_request.processed_by = request.user
            change_request.processed_at = timezone.now()
            change_request.save()
        
        return Response({'message': '调课申请已批准'})

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        if not (request.user.is_admin or request.user.is_staff_user):
            return Response(
                {'error': '只有管理员或教务人员可以审批调课申请'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        change_request = self.get_object()
        
        if change_request.status != 'pending':
            return Response(
                {'error': '只有待审批状态的申请可以处理'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reject_reason = request.data.get('reject_reason', '')
        if not reject_reason:
            return Response(
                {'error': '请提供驳回原因'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        change_request.status = 'rejected'
        change_request.processed_by = request.user
        change_request.processed_at = timezone.now()
        change_request.reject_reason = reject_reason
        change_request.save()
        
        return Response({'message': '调课申请已驳回'})

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        change_request = self.get_object()
        
        if change_request.requested_by != request.user:
            return Response(
                {'error': '只能取消自己的调课申请'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if change_request.status != 'pending':
            return Response(
                {'error': '只有待审批状态的申请可以取消'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        change_request.status = 'cancelled'
        change_request.save()
        
        return Response({'message': '调课申请已取消'})
