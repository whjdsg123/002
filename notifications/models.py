from django.db import models
from django.utils.translation import gettext_lazy as _
from accounts.models import User


class NotificationType(models.TextChoices):
    SYSTEM = 'system', _('系统通知')
    ENROLLMENT = 'enrollment', _('选课通知')
    GRADE = 'grade', _('成绩通知')
    SCHEDULE = 'schedule', _('排课通知')
    ACHIEVEMENT = 'achievement', _('成果通知')
    LAB = 'lab', _('实验室通知')
    TODO = 'todo', _('待办提醒')
    REMINDER = 'reminder', _('提醒')


class NotificationPriority(models.TextChoices):
    LOW = 'low', _('低')
    MEDIUM = 'medium', _('中')
    HIGH = 'high', _('高')
    URGENT = 'urgent', _('紧急')


class Notification(models.Model):
    title = models.CharField('标题', max_length=200)
    content = models.TextField('内容')
    notification_type = models.CharField(
        '通知类型',
        max_length=20,
        choices=NotificationType.choices,
        default=NotificationType.SYSTEM
    )
    priority = models.CharField(
        '优先级',
        max_length=10,
        choices=NotificationPriority.choices,
        default=NotificationPriority.MEDIUM
    )
    
    sender = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='发送者',
        blank=True,
        null=True,
        related_name='sent_notifications'
    )
    receiver = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='接收者',
        related_name='received_notifications'
    )
    
    is_read = models.BooleanField('是否已读', default=False)
    read_at = models.DateTimeField('阅读时间', blank=True, null=True)
    is_important = models.BooleanField('是否重要', default=False)
    is_archived = models.BooleanField('是否归档', default=False)
    
    related_model = models.CharField('关联模型', max_length=100, blank=True, null=True)
    related_object_id = models.IntegerField('关联对象ID', blank=True, null=True)
    action_url = models.CharField('操作链接', max_length=500, blank=True, null=True)
    action_text = models.CharField('操作文本', max_length=100, blank=True, null=True)
    
    send_via_email = models.BooleanField('发送邮件', default=True)
    email_sent = models.BooleanField('邮件已发送', default=False)
    email_sent_at = models.DateTimeField('邮件发送时间', blank=True, null=True)
    
    send_via_sms = models.BooleanField('发送短信', default=False)
    sms_sent = models.BooleanField('短信已发送', default=False)
    sms_sent_at = models.DateTimeField('短信发送时间', blank=True, null=True)
    
    scheduled_send_time = models.DateTimeField('定时发送时间', blank=True, null=True)
    is_sent = models.BooleanField('是否已发送', default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '通知'
        verbose_name_plural = '通知'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} - {self.receiver.get_full_name()}'

    def mark_as_read(self):
        if not self.is_read:
            from django.utils import timezone
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=['is_read', 'read_at'])


class TodoItem(models.Model):
    TODO_STATUS = [
        ('pending', '待处理'),
        ('in_progress', '处理中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
    ]
    
    TODO_CATEGORY = [
        ('enrollment_approve', '选课审批'),
        ('grade_submit', '成绩提交'),
        ('grade_approve', '成绩审核'),
        ('schedule_change', '调课审批'),
        ('achievement_approve', '成果审核'),
        ('lab_approve', '实验室预约审批'),
        ('document_archive', '文档归档'),
        ('other', '其他'),
    ]

    title = models.CharField('标题', max_length=200)
    description = models.TextField('描述', blank=True, null=True)
    category = models.CharField('分类', max_length=50, choices=TODO_CATEGORY)
    
    assignee = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='负责人',
        related_name='todos'
    )
    creator = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='创建人',
        blank=True,
        null=True,
        related_name='created_todos'
    )
    
    status = models.CharField(
        '状态',
        max_length=20,
        choices=TODO_STATUS,
        default='pending'
    )
    priority = models.CharField(
        '优先级',
        max_length=10,
        choices=NotificationPriority.choices,
        default=NotificationPriority.MEDIUM
    )
    
    due_date = models.DateField('截止日期', blank=True, null=True)
    due_time = models.TimeField('截止时间', blank=True, null=True)
    
    reminder_sent = models.BooleanField('提醒已发送', default=False)
    reminder_sent_at = models.DateTimeField('提醒发送时间', blank=True, null=True)
    overdue_reminder_sent = models.BooleanField('逾期提醒已发送', default=False)
    
    related_model = models.CharField('关联模型', max_length=100, blank=True, null=True)
    related_object_id = models.IntegerField('关联对象ID', blank=True, null=True)
    action_url = models.CharField('操作链接', max_length=500, blank=True, null=True)
    
    completed_at = models.DateTimeField('完成时间', blank=True, null=True)
    completed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='完成人',
        blank=True,
        null=True,
        related_name='completed_todos'
    )
    completion_note = models.TextField('完成备注', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '待办事项'
        verbose_name_plural = '待办事项'
        ordering = ['-priority', 'due_date', 'due_time']

    def __str__(self):
        return f'{self.title} - {self.assignee.get_full_name()} ({self.get_status_display()})'

    @property
    def is_overdue(self):
        from django.utils import timezone
        if self.status == 'completed':
            return False
        if not self.due_date:
            return False
        now = timezone.now().date()
        if self.due_date < now:
            return True
        if self.due_date == now and self.due_time:
            current_time = timezone.now().time()
            return current_time > self.due_time
        return False

    def mark_as_complete(self, user=None, note=''):
        from django.utils import timezone
        self.status = 'completed'
        self.completed_at = timezone.now()
        if user:
            self.completed_by = user
        if note:
            self.completion_note = note
        self.save(update_fields=['status', 'completed_at', 'completed_by', 'completion_note'])


class NotificationTemplate(models.Model):
    name = models.CharField('模板名称', max_length=100)
    template_type = models.CharField(
        '模板类型',
        max_length=20,
        choices=NotificationType.choices
    )
    subject = models.CharField('邮件主题/通知标题', max_length=200)
    content = models.TextField('内容模板')
    variables = models.TextField('可用变量', blank=True, null=True, help_text='用逗号分隔')
    
    is_active = models.BooleanField('是否启用', default=True)
    is_default = models.BooleanField('是否默认', default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '通知模板'
        verbose_name_plural = '通知模板'
        ordering = ['template_type', '-is_default']

    def __str__(self):
        return f'{self.name} ({self.get_template_type_display()})'

    def render(self, context):
        from string import Template
        template = Template(self.content)
        return template.safe_substitute(context)

    def render_subject(self, context):
        from string import Template
        template = Template(self.subject)
        return template.safe_substitute(context)


class NotificationLog(models.Model):
    notification = models.ForeignKey(
        Notification,
        on_delete=models.SET_NULL,
        verbose_name='通知',
        blank=True,
        null=True,
        related_name='logs'
    )
    receiver = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='接收者',
        related_name='notification_logs'
    )
    channel = models.CharField(
        '发送渠道',
        max_length=20,
        choices=[('in_app', '站内信'), ('email', '邮件'), ('sms', '短信')]
    )
    status = models.CharField(
        '发送状态',
        max_length=20,
        choices=[('success', '成功'), ('failed', '失败'), ('pending', '待发送')]
    )
    error_message = models.TextField('错误信息', blank=True, null=True)
    sent_at = models.DateTimeField('发送时间', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '通知发送日志'
        verbose_name_plural = '通知发送日志'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.receiver.get_full_name()} - {self.get_channel_display()} - {self.get_status_display()}'


class ReminderRule(models.Model):
    REMINDER_TRIGGER = [
        ('enrollment_deadline', '选课截止前'),
        ('grade_submit_deadline', '成绩提交截止前'),
        ('grade_approve_deadline', '成绩审核截止前'),
        ('lab_reservation', '实验室预约开始前'),
        ('class_reminder', '上课前提醒'),
        ('todo_due', '待办截止前'),
    ]

    name = models.CharField('规则名称', max_length=100)
    trigger_type = models.CharField('触发类型', max_length=50, choices=REMINDER_TRIGGER)
    reminder_time = models.IntegerField('提前时间(分钟)', default=60)
    
    is_active = models.BooleanField('是否启用', default=True)
    send_via_email = models.BooleanField('发送邮件', default=True)
    send_via_in_app = models.BooleanField('发送站内信', default=True)
    send_via_sms = models.BooleanField('发送短信', default=False)
    
    template = models.ForeignKey(
        NotificationTemplate,
        on_delete=models.SET_NULL,
        verbose_name='通知模板',
        blank=True,
        null=True
    )
    
    description = models.TextField('描述', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '提醒规则'
        verbose_name_plural = '提醒规则'
        ordering = ['trigger_type', 'reminder_time']

    def __str__(self):
        return f'{self.name} (提前{self.reminder_time}分钟)'
