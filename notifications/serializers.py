from rest_framework import serializers
from .models import Notification, TodoItem, NotificationTemplate, NotificationLog, ReminderRule, NotificationType, NotificationPriority


class NotificationSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source='sender.get_full_name', read_only=True, allow_null=True)
    receiver_name = serializers.CharField(source='receiver.get_full_name', read_only=True)
    notification_type_display = serializers.CharField(source='get_notification_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    
    class Meta:
        model = Notification
        fields = [
            'id', 'title', 'content', 'notification_type', 'notification_type_display',
            'priority', 'priority_display', 'sender', 'sender_name', 'receiver', 'receiver_name',
            'is_read', 'read_at', 'is_important', 'is_archived',
            'related_model', 'related_object_id', 'action_url', 'action_text',
            'send_via_email', 'email_sent', 'email_sent_at',
            'send_via_sms', 'sms_sent', 'sms_sent_at',
            'scheduled_send_time', 'is_sent', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'sender', 'is_read', 'read_at', 'is_archived',
            'email_sent', 'email_sent_at', 'sms_sent', 'sms_sent_at',
            'is_sent', 'created_at', 'updated_at'
        ]


class NotificationListSerializer(serializers.ModelSerializer):
    notification_type_display = serializers.CharField(source='get_notification_type_display', read_only=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    sender_name = serializers.CharField(source='sender.get_full_name', read_only=True, allow_null=True)
    
    class Meta:
        model = Notification
        fields = [
            'id', 'title', 'notification_type', 'notification_type_display',
            'priority', 'priority_display', 'sender_name',
            'is_read', 'read_at', 'is_important',
            'action_url', 'action_text', 'created_at'
        ]


class NotificationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(required=True, max_length=200)
    content = serializers.CharField(required=True)
    notification_type = serializers.ChoiceField(choices=NotificationType.choices, default=NotificationType.SYSTEM)
    priority = serializers.ChoiceField(choices=NotificationPriority.choices, default=NotificationPriority.MEDIUM)
    receiver_ids = serializers.ListField(child=serializers.IntegerField(), required=True)
    send_via_email = serializers.BooleanField(default=True)
    send_via_sms = serializers.BooleanField(default=False)
    related_model = serializers.CharField(required=False, allow_null=True, max_length=100)
    related_object_id = serializers.IntegerField(required=False, allow_null=True)
    action_url = serializers.CharField(required=False, allow_null=True, max_length=500)
    action_text = serializers.CharField(required=False, allow_null=True, max_length=100)


class TodoItemSerializer(serializers.ModelSerializer):
    assignee_name = serializers.CharField(source='assignee.get_full_name', read_only=True)
    creator_name = serializers.CharField(source='creator.get_full_name', read_only=True, allow_null=True)
    completed_by_name = serializers.CharField(source='completed_by.get_full_name', read_only=True, allow_null=True)
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = TodoItem
        fields = [
            'id', 'title', 'description', 'category', 'category_display',
            'assignee', 'assignee_name', 'creator', 'creator_name',
            'status', 'status_display', 'priority', 'priority_display',
            'due_date', 'due_time',
            'reminder_sent', 'reminder_sent_at', 'overdue_reminder_sent',
            'related_model', 'related_object_id', 'action_url',
            'completed_at', 'completed_by', 'completed_by_name', 'completion_note',
            'is_overdue', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'assignee', 'creator', 'status', 'reminder_sent', 'reminder_sent_at',
            'overdue_reminder_sent', 'completed_at', 'completed_by',
            'created_at', 'updated_at'
        ]


class TodoItemListSerializer(serializers.ModelSerializer):
    priority_display = serializers.CharField(source='get_priority_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = TodoItem
        fields = [
            'id', 'title', 'category', 'category_display',
            'status', 'status_display', 'priority', 'priority_display',
            'due_date', 'due_time', 'action_url',
            'is_overdue', 'created_at'
        ]


class TodoItemCreateSerializer(serializers.Serializer):
    title = serializers.CharField(required=True, max_length=200)
    description = serializers.CharField(required=False, allow_null=True)
    category = serializers.ChoiceField(choices=TodoItem.TODO_CATEGORY, default='other')
    assignee_id = serializers.IntegerField(required=True)
    priority = serializers.ChoiceField(choices=NotificationPriority.choices, default=NotificationPriority.MEDIUM)
    due_date = serializers.DateField(required=False, allow_null=True)
    due_time = serializers.TimeField(required=False, allow_null=True)
    related_model = serializers.CharField(required=False, allow_null=True, max_length=100)
    related_object_id = serializers.IntegerField(required=False, allow_null=True)
    action_url = serializers.CharField(required=False, allow_null=True, max_length=500)


class NotificationTemplateSerializer(serializers.ModelSerializer):
    template_type_display = serializers.CharField(source='get_template_type_display', read_only=True)
    
    class Meta:
        model = NotificationTemplate
        fields = [
            'id', 'name', 'template_type', 'template_type_display',
            'subject', 'content', 'variables',
            'is_active', 'is_default', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class NotificationLogSerializer(serializers.ModelSerializer):
    receiver_name = serializers.CharField(source='receiver.get_full_name', read_only=True)
    channel_display = serializers.CharField(source='get_channel_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = NotificationLog
        fields = [
            'id', 'notification', 'receiver', 'receiver_name',
            'channel', 'channel_display', 'status', 'status_display',
            'error_message', 'sent_at', 'created_at'
        ]


class ReminderRuleSerializer(serializers.ModelSerializer):
    trigger_type_display = serializers.CharField(source='get_trigger_type_display', read_only=True)
    template_name = serializers.CharField(source='template.name', read_only=True, allow_null=True)
    
    class Meta:
        model = ReminderRule
        fields = [
            'id', 'name', 'trigger_type', 'trigger_type_display',
            'reminder_time', 'is_active', 'send_via_email',
            'send_via_in_app', 'send_via_sms', 'template', 'template_name',
            'description', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class MarkAsReadSerializer(serializers.Serializer):
    notification_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    mark_all = serializers.BooleanField(default=False)


class MarkTodoCompleteSerializer(serializers.Serializer):
    completion_note = serializers.CharField(required=False, allow_null=True)
