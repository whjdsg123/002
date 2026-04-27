from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Q
from django.utils import timezone
from .models import (
    Notification, TodoItem, NotificationTemplate, NotificationLog, ReminderRule,
    NotificationType, NotificationPriority
)
from .serializers import (
    NotificationSerializer, NotificationListSerializer, NotificationCreateSerializer,
    TodoItemSerializer, TodoItemListSerializer, TodoItemCreateSerializer,
    NotificationTemplateSerializer, NotificationLogSerializer, ReminderRuleSerializer,
    MarkAsReadSerializer, MarkTodoCompleteSerializer
)
from .tasks import process_notification, create_notification_for_users
from core.permissions import IsAdmin, IsAdminOrStaff


class NotificationViewSet(viewsets.ModelViewSet):
    queryset = Notification.objects.select_related(
        'sender', 'receiver'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['notification_type', 'priority', 'is_read', 'is_important', 'is_archived']
    search_fields = ['title', 'content']
    ordering_fields = ['created_at', 'priority']

    def get_serializer_class(self):
        if self.action == 'list':
            return NotificationListSerializer
        elif self.action == 'create':
            return NotificationCreateSerializer
        return NotificationSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not (user.is_admin or user.is_staff_user):
            queryset = queryset.filter(receiver=user)
        
        return queryset

    @action(detail=False, methods=['get'])
    def unread(self, request):
        notifications = self.get_queryset().filter(
            receiver=request.user,
            is_read=False
        ).order_by('-created_at')
        
        page = self.paginate_queryset(notifications)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(notifications, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        count = Notification.objects.filter(
            receiver=request.user,
            is_read=False
        ).count()
        return Response({'count': count})

    @action(detail=False, methods=['post'])
    def mark_as_read(self, request):
        serializer = MarkAsReadSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        mark_all = serializer.validated_data.get('mark_all', False)
        notification_ids = serializer.validated_data.get('notification_ids', [])
        
        if mark_all:
            Notification.objects.filter(
                receiver=request.user,
                is_read=False
            ).update(is_read=True, read_at=timezone.now())
        else:
            if not notification_ids:
                return Response(
                    {'error': '请提供要标记为已读的通知ID或设置mark_all为true'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            Notification.objects.filter(
                receiver=request.user,
                id__in=notification_ids
            ).update(is_read=True, read_at=timezone.now())
        
        return Response({'message': '已标记为已读'})

    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        
        if notification.receiver != request.user:
            return Response(
                {'error': '只能标记自己的通知为已读'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=['is_read', 'read_at'])
        
        return Response({'message': '已标记为已读'})

    @action(detail=True, methods=['post'])
    def mark_important(self, request, pk=None):
        notification = self.get_object()
        
        if notification.receiver != request.user:
            return Response(
                {'error': '只能标记自己的通知'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        notification.is_important = not notification.is_important
        notification.save(update_fields=['is_important'])
        
        return Response({
            'message': '已更新重要标记',
            'is_important': notification.is_important
        })

    @action(detail=True, methods=['post'])
    def archive(self, request, pk=None):
        notification = self.get_object()
        
        if notification.receiver != request.user:
            return Response(
                {'error': '只能归档自己的通知'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        notification.is_archived = True
        notification.save(update_fields=['is_archived'])
        
        return Response({'message': '已归档'})

    @action(detail=False, methods=['post'], permission_classes=[IsAdminOrStaff])
    def send_bulk(self, request):
        serializer = NotificationCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        data = serializer.validated_data
        
        notification_ids = create_notification_for_users.delay(
            user_ids=data['receiver_ids'],
            title=data['title'],
            content=data['content'],
            notification_type=data.get('notification_type', NotificationType.SYSTEM),
            priority=data.get('priority', NotificationPriority.MEDIUM),
            send_via_email=data.get('send_via_email', True),
            send_via_sms=data.get('send_via_sms', False),
            related_model=data.get('related_model'),
            related_object_id=data.get('related_object_id'),
            action_url=data.get('action_url'),
            action_text=data.get('action_text')
        )
        
        return Response({
            'message': '通知已发送',
            'notification_ids': notification_ids
        })


class TodoItemViewSet(viewsets.ModelViewSet):
    queryset = TodoItem.objects.select_related(
        'assignee', 'creator', 'completed_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['category', 'status', 'priority']
    search_fields = ['title', 'description']
    ordering_fields = ['due_date', 'priority', 'created_at']

    def get_serializer_class(self):
        if self.action == 'list':
            return TodoItemListSerializer
        elif self.action == 'create':
            return TodoItemCreateSerializer
        return TodoItemSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not (user.is_admin or user.is_staff_user):
            queryset = queryset.filter(assignee=user)
        
        return queryset

    def perform_create(self, serializer):
        from accounts.models import User
        
        assignee_id = serializer.validated_data.get('assignee_id')
        assignee = User.objects.get(id=assignee_id)
        
        serializer.save(
            creator=self.request.user,
            assignee=assignee
        )

    @action(detail=False, methods=['get'])
    def my_todos(self, request):
        todos = TodoItem.objects.filter(
            assignee=request.user
        ).order_by('priority', 'due_date')
        
        page = self.paginate_queryset(todos)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(todos, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def pending(self, request):
        todos = self.get_queryset().filter(
            status='pending'
        ).order_by('priority', 'due_date')
        
        page = self.paginate_queryset(todos)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(todos, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def overdue(self, request):
        from datetime import datetime, time
        from django.db.models import Q
        
        now = timezone.now()
        today = now.date()
        now_time = now.time()
        
        overdue_todos = self.get_queryset().filter(
            status='pending'
        ).filter(
            Q(due_date__lt=today) |
            Q(due_date=today, due_time__isnull=False, due_time__lt=now_time)
        ).order_by('priority', 'due_date')
        
        page = self.paginate_queryset(overdue_todos)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(overdue_todos, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def start(self, request, pk=None):
        todo = self.get_object()
        
        if todo.assignee != request.user:
            return Response(
                {'error': '只能处理自己的待办事项'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if todo.status != 'pending':
            return Response(
                {'error': '只有待处理状态的待办事项可以开始'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        todo.status = 'in_progress'
        todo.save(update_fields=['status'])
        
        return Response({'message': '已开始处理'})

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        todo = self.get_object()
        
        if todo.assignee != request.user:
            return Response(
                {'error': '只能完成自己的待办事项'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        serializer = MarkTodoCompleteSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        completion_note = serializer.validated_data.get('completion_note', '')
        
        todo.status = 'completed'
        todo.completed_at = timezone.now()
        todo.completed_by = request.user
        if completion_note:
            todo.completion_note = completion_note
        todo.save(update_fields=['status', 'completed_at', 'completed_by', 'completion_note'])
        
        return Response({'message': '已完成'})

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        todo = self.get_object()
        
        if todo.creator != request.user and todo.assignee != request.user:
            return Response(
                {'error': '没有权限取消此待办事项'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if todo.status == 'completed':
            return Response(
                {'error': '已完成的待办事项无法取消'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        todo.status = 'cancelled'
        todo.save(update_fields=['status'])
        
        return Response({'message': '已取消'})


class NotificationTemplateViewSet(viewsets.ModelViewSet):
    queryset = NotificationTemplate.objects.all()
    serializer_class = NotificationTemplateSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['template_type', 'is_active', 'is_default']
    search_fields = ['name', 'subject']
    ordering_fields = ['template_type', 'name']

    @action(detail=True, methods=['post'])
    def render(self, request, pk=None):
        template = self.get_object()
        
        context = request.data.get('context', {})
        
        try:
            rendered_content = template.render(context)
            rendered_subject = template.render_subject(context)
            
            return Response({
                'subject': rendered_subject,
                'content': rendered_content
            })
        except Exception as e:
            return Response(
                {'error': f'模板渲染失败: {str(e)}'},
                status=status.HTTP_400_BAD_REQUEST
            )


class NotificationLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = NotificationLog.objects.select_related(
        'notification', 'receiver'
    ).all()
    serializer_class = NotificationLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['channel', 'status']
    search_fields = ['receiver__username', 'receiver__first_name', 'receiver__last_name']
    ordering_fields = ['created_at']


class ReminderRuleViewSet(viewsets.ModelViewSet):
    queryset = ReminderRule.objects.select_related('template').all()
    serializer_class = ReminderRuleSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['trigger_type', 'is_active']
    search_fields = ['name', 'description']
    ordering_fields = ['trigger_type', 'reminder_time']
