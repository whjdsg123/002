from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from django.utils import timezone
from django.http import HttpResponse
import base64
from io import BytesIO
from .models import (
    Lab, LabTimeSlot, Reservation, ReservationParticipant,
    LabEquipment, MaintenanceRecord, LabType, ReservationStatus, CheckInStatus
)
from .serializers import (
    LabSerializer, LabListSerializer, LabTimeSlotSerializer,
    ReservationSerializer, ReservationListSerializer, ReservationCreateSerializer,
    LabEquipmentSerializer, MaintenanceRecordSerializer,
    ReservationParticipantSerializer, CheckInSerializer, CheckOutSerializer
)
from core.permissions import IsAdmin, IsAdminOrStaff, IsLabManager
from accounts.models import UserRole
from notifications.models import Notification, NotificationType, NotificationPriority
from notifications.tasks import process_notification
import logging

logger = logging.getLogger(__name__)


class LabViewSet(viewsets.ModelViewSet):
    queryset = Lab.objects.select_related(
        'department', 'manager'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['lab_type', 'department', 'is_active', 'requires_approval']
    search_fields = ['name', 'code', 'building', 'room_number']
    ordering_fields = ['building', 'room_number', 'capacity']

    def get_serializer_class(self):
        if self.action == 'list':
            return LabListSerializer
        return LabSerializer

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAdminOrStaff()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_lab_manager:
            queryset = queryset.filter(manager=user)
        
        return queryset

    @action(detail=False, methods=['get'])
    def available(self, request):
        from core.utils import RoomResourceManager
        from datetime import datetime
        
        date_str = request.query_params.get('date')
        start_time_str = request.query_params.get('start_time')
        end_time_str = request.query_params.get('end_time')
        lab_type = request.query_params.get('lab_type')
        capacity = request.query_params.get('capacity')
        department_id = request.query_params.get('department')
        
        if not all([date_str, start_time_str, end_time_str]):
            return Response(
                {'error': '请提供日期、开始时间和结束时间'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            date = datetime.strptime(date_str, '%Y-%m-%d').date()
            start_time = datetime.strptime(start_time_str, '%H:%M').time()
            end_time = datetime.strptime(end_time_str, '%H:%M').time()
        except ValueError:
            return Response(
                {'error': '日期或时间格式错误'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        labs = Lab.objects.filter(is_active=True)
        
        if lab_type:
            labs = labs.filter(lab_type=lab_type)
        
        if capacity:
            labs = labs.filter(capacity__gte=int(capacity))
        
        if department_id:
            labs = labs.filter(department_id=department_id)
        
        conflicting_reservations = Reservation.objects.filter(
            date=date,
            status__in=[ReservationStatus.APPROVED, ReservationStatus.IN_PROGRESS],
            start_time__lt=end_time,
            end_time__gt=start_time
        ).values_list('lab_id', flat=True)
        
        available_labs = labs.exclude(id__in=conflicting_reservations)
        
        serializer = LabListSerializer(available_labs, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def schedule(self, request, pk=None):
        lab = self.get_object()
        date_str = request.query_params.get('date')
        
        reservations = Reservation.objects.filter(
            lab=lab,
            status__in=[ReservationStatus.APPROVED, ReservationStatus.IN_PROGRESS]
        ).select_related('requester')
        
        if date_str:
            try:
                from datetime import datetime
                date = datetime.strptime(date_str, '%Y-%m-%d').date()
                reservations = reservations.filter(date=date)
            except ValueError:
                pass
        
        serializer = ReservationListSerializer(reservations, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['get'])
    def qr_code(self, request, pk=None):
        lab = self.get_object()
        
        if not lab.qr_code:
            lab.generate_qr_code()
            lab.save()
        
        return Response({
            'lab_id': lab.id,
            'lab_code': lab.code,
            'qr_code_url': request.build_absolute_uri(lab.qr_code.url) if lab.qr_code else None
        })

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def regenerate_qr(self, request, pk=None):
        lab = self.get_object()
        
        lab.generate_qr_code()
        lab.save()
        
        return Response({
            'message': '二维码已重新生成',
            'qr_code_url': request.build_absolute_uri(lab.qr_code.url) if lab.qr_code else None
        })


class LabTimeSlotViewSet(viewsets.ModelViewSet):
    queryset = LabTimeSlot.objects.select_related('lab').all()
    serializer_class = LabTimeSlotSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['lab', 'day_of_week', 'is_available']
    ordering_fields = ['day_of_week', 'start_time']


class ReservationViewSet(viewsets.ModelViewSet):
    queryset = Reservation.objects.select_related(
        'lab', 'requester', 'approved_by'
    ).prefetch_related('participants').all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['lab', 'status', 'check_in_status', 'date']
    search_fields = ['purpose', 'requester__username', 'requester__first_name']
    ordering_fields = ['date', 'start_time', 'created_at']

    def get_serializer_class(self):
        if self.action == 'list':
            return ReservationListSerializer
        elif self.action == 'create':
            return ReservationCreateSerializer
        return ReservationSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not (user.is_admin or user.is_staff_user or user.is_lab_manager):
            queryset = queryset.filter(
                requester=user
            ) | queryset.filter(
                participants__user=user
            )
            queryset = queryset.distinct()
        
        return queryset

    def perform_create(self, serializer):
        participant_ids = serializer.validated_data.pop('participant_ids', [])
        lab = serializer.validated_data.get('lab')
        
        reservation = serializer.save(
            requester=self.request.user
        )
        
        if not lab.requires_approval:
            reservation.status = ReservationStatus.APPROVED
            reservation.approved_by = self.request.user
            reservation.approved_at = timezone.now()
            reservation.save(update_fields=['status', 'approved_by', 'approved_at'])
        
        for participant_id in participant_ids:
            from accounts.models import User
            try:
                user = User.objects.get(id=participant_id)
                ReservationParticipant.objects.create(
                    reservation=reservation,
                    user=user
                )
            except User.DoesNotExist:
                pass

    @action(detail=False, methods=['get'])
    def my_reservations(self, request):
        reservations = Reservation.objects.filter(
            requester=request.user
        ).select_related('lab')
        
        page = self.paginate_queryset(reservations)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(reservations, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrStaff])
    def pending_approval(self, request):
        reservations = Reservation.objects.filter(
            status=ReservationStatus.PENDING
        ).select_related('lab', 'requester').order_by('-created_at')
        
        page = self.paginate_queryset(reservations)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(reservations, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def approve(self, request, pk=None):
        reservation = self.get_object()
        
        if reservation.status != ReservationStatus.PENDING:
            return Response(
                {'error': '只有待审批状态的预约可以通过'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if reservation.check_conflict(exclude_self=True):
            return Response(
                {'error': '预约时间与其他预约冲突'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reservation.status = ReservationStatus.APPROVED
        reservation.approved_by = request.user
        reservation.approved_at = timezone.now()
        reservation.save(update_fields=['status', 'approved_by', 'approved_at'])
        
        notification = Notification.objects.create(
            title=f"实验室预约已通过",
            content=f"您预约的实验室 \"{reservation.lab.name}\" ({reservation.date} {reservation.start_time}-{reservation.end_time}) 已通过审批。",
            notification_type=NotificationType.LAB,
            receiver=reservation.requester,
            related_model='Reservation',
            related_object_id=reservation.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '预约已通过'})

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def reject(self, request, pk=None):
        reservation = self.get_object()
        
        if reservation.status != ReservationStatus.PENDING:
            return Response(
                {'error': '只有待审批状态的预约可以驳回'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reject_reason = request.data.get('reject_reason', '')
        if not reject_reason:
            return Response(
                {'error': '请提供驳回原因'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reservation.status = ReservationStatus.REJECTED
        reservation.reject_reason = reject_reason
        reservation.save(update_fields=['status', 'reject_reason'])
        
        notification = Notification.objects.create(
            title=f"实验室预约被驳回",
            content=f"您预约的实验室 \"{reservation.lab.name}\" ({reservation.date} {reservation.start_time}-{reservation.end_time}) 被驳回。驳回原因：{reject_reason}",
            notification_type=NotificationType.LAB,
            priority=NotificationPriority.HIGH,
            receiver=reservation.requester,
            related_model='Reservation',
            related_object_id=reservation.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '预约已驳回'})

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        reservation = self.get_object()
        
        if reservation.requester != request.user and not (request.user.is_admin or request.user.is_staff_user):
            return Response(
                {'error': '只能取消自己的预约'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if reservation.status not in [ReservationStatus.PENDING, ReservationStatus.APPROVED]:
            return Response(
                {'error': '只有待审批或已通过状态的预约可以取消'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reservation.status = ReservationStatus.CANCELLED
        reservation.save(update_fields=['status'])
        
        return Response({'message': '预约已取消'})

    @action(detail=True, methods=['post'])
    def check_in(self, request, pk=None):
        reservation = self.get_object()
        
        serializer = CheckInSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        user_id = serializer.validated_data.get('user_id')
        user = None
        
        if user_id:
            from accounts.models import User
            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                return Response(
                    {'error': '用户不存在'},
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            user = request.user
        
        success, message = reservation.check_in(user)
        
        if success:
            return Response({
                'message': message,
                'check_in_time': reservation.check_in_time
            })
        else:
            return Response(
                {'error': message},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=True, methods=['post'])
    def check_out(self, request, pk=None):
        reservation = self.get_object()
        
        serializer = CheckOutSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        user = request.user
        
        success, message = reservation.check_out(user)
        
        if success:
            return Response({
                'message': message,
                'check_out_time': reservation.check_out_time,
                'actual_duration': str(reservation.actual_duration) if reservation.actual_duration else None
            })
        else:
            return Response(
                {'error': message},
                status=status.HTTP_400_BAD_REQUEST
            )

    @action(detail=True, methods=['get'])
    def qr_code(self, request, pk=None):
        reservation = self.get_object()
        
        qr_image = reservation.generate_checkin_qr_code()
        
        if qr_image:
            buffer = BytesIO()
            qr_image.seek(0)
            buffer.write(qr_image.read())
            buffer.seek(0)
            
            qr_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
            
            return Response({
                'reservation_id': reservation.id,
                'lab_name': reservation.lab.name,
                'date': reservation.date,
                'start_time': str(reservation.start_time),
                'qr_code': f'data:image/png;base64,{qr_base64}',
                'qr_code_data': reservation.qr_code_data
            })
        
        return Response(
            {'error': '无法生成二维码'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    @action(detail=False, methods=['post'])
    def scan_qr(self, request):
        qr_data = request.data.get('qr_data')
        
        if not qr_data:
            return Response(
                {'error': '请提供二维码数据'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        parts = qr_data.split(':')
        
        if len(parts) < 2:
            return Response(
                {'error': '无效的二维码数据'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        qr_type = parts[0]
        
        if qr_type == 'reservation':
            if len(parts) < 2:
                return Response(
                    {'error': '无效的预约二维码'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            reservation_id = parts[1]
            
            try:
                reservation = Reservation.objects.get(id=reservation_id)
            except Reservation.DoesNotExist:
                return Response(
                    {'error': '预约不存在'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            success, message = reservation.check_in(request.user)
            
            if success:
                return Response({
                    'message': message,
                    'reservation': {
                        'id': reservation.id,
                        'lab': reservation.lab.name,
                        'date': reservation.date,
                        'start_time': str(reservation.start_time),
                        'end_time': str(reservation.end_time)
                    },
                    'check_in_time': reservation.check_in_time
                })
            else:
                return Response(
                    {'error': message},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        elif qr_type == 'lab':
            if len(parts) < 2:
                return Response(
                    {'error': '无效的实验室二维码'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            lab_id = parts[1]
            
            try:
                lab = Lab.objects.get(id=lab_id)
            except Lab.DoesNotExist:
                return Response(
                    {'error': '实验室不存在'},
                    status=status.HTTP_404_NOT_FOUND
                )
            
            now = timezone.now()
            today = now.date()
            current_time = now.time()
            
            current_reservation = Reservation.objects.filter(
                lab=lab,
                date=today,
                status__in=[ReservationStatus.APPROVED, ReservationStatus.IN_PROGRESS],
                start_time__lte=current_time,
                end_time__gte=current_time
            ).first()
            
            if not current_reservation:
                return Response(
                    {'error': '当前时间没有有效的预约'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            success, message = current_reservation.check_in(request.user)
            
            if success:
                return Response({
                    'message': message,
                    'reservation': {
                        'id': current_reservation.id,
                        'lab': current_reservation.lab.name,
                        'date': current_reservation.date,
                        'start_time': str(current_reservation.start_time),
                        'end_time': str(current_reservation.end_time)
                    },
                    'check_in_time': current_reservation.check_in_time
                })
            else:
                return Response(
                    {'error': message},
                    status=status.HTTP_400_BAD_REQUEST
                )
        
        return Response(
            {'error': '不支持的二维码类型'},
            status=status.HTTP_400_BAD_REQUEST
        )


class LabEquipmentViewSet(viewsets.ModelViewSet):
    queryset = LabEquipment.objects.select_related('lab').all()
    serializer_class = LabEquipmentSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['lab', 'status']
    search_fields = ['name', 'model', 'serial_number']
    ordering_fields = ['name', 'created_at']


class MaintenanceRecordViewSet(viewsets.ModelViewSet):
    queryset = MaintenanceRecord.objects.select_related(
        'lab', 'equipment'
    ).all()
    serializer_class = MaintenanceRecordSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['lab', 'maintenance_type']
    search_fields = ['description', 'technician']
    ordering_fields = ['start_date', 'created_at']


class ReservationParticipantViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ReservationParticipant.objects.select_related(
        'reservation', 'user'
    ).all()
    serializer_class = ReservationParticipantSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['reservation', 'check_in_status']
    search_fields = ['user__username', 'user__first_name']
