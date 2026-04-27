from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from accounts.models import User, Department, UserRole


class ApprovalLevel(models.TextChoices):
    LEVEL_1 = 'level_1', _('一级审批')
    LEVEL_2 = 'level_2', _('二级审批')
    LEVEL_3 = 'level_3', _('三级审批')


class ApprovalStatus(models.TextChoices):
    PENDING = 'pending', _('待审批')
    IN_PROGRESS = 'in_progress', _('审批中')
    APPROVED = 'approved', _('已通过')
    REJECTED = 'rejected', _('已驳回')
    CANCELLED = 'cancelled', _('已取消')


class ApprovalFlow(models.Model):
    name = models.CharField('流程名称', max_length=100)
    code = models.CharField('流程代码', max_length=50, unique=True)
    description = models.TextField('流程描述', blank=True, null=True)
    is_active = models.BooleanField('是否启用', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '审批流程'
        verbose_name_plural = '审批流程'
        ordering = ['code']

    def __str__(self):
        return f'{self.name} ({self.code})'

    @property
    def current_step(self):
        return self.steps.filter(is_active=True).order_by('order').first()

    def get_step_by_level(self, level):
        try:
            return self.steps.get(level=level, is_active=True)
        except ApprovalStep.DoesNotExist:
            return None


class ApprovalStep(models.Model):
    flow = models.ForeignKey(
        ApprovalFlow,
        on_delete=models.CASCADE,
        verbose_name='所属流程',
        related_name='steps'
    )
    name = models.CharField('步骤名称', max_length=100)
    level = models.CharField(
        '审批级别',
        max_length=20,
        choices=ApprovalLevel.choices,
        default=ApprovalLevel.LEVEL_1
    )
    order = models.IntegerField('排序', default=0)
    
    approver_role = models.CharField(
        '审批人角色',
        max_length=20,
        choices=UserRole.choices,
        blank=True,
        null=True,
        help_text='如果指定了角色，则该角色的用户都可以审批'
    )
    approver_department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        verbose_name='审批人所属院系',
        blank=True,
        null=True,
        help_text='如果指定了院系，则只有该院系的指定角色可以审批'
    )
    approver = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='指定审批人',
        blank=True,
        null=True,
        related_name='approval_steps',
        help_text='如果指定了具体用户，则只有该用户可以审批'
    )
    
    auto_approve = models.BooleanField('自动通过', default=False)
    requires_comment = models.BooleanField('必须填写意见', default=False)
    is_active = models.BooleanField('是否启用', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '审批步骤'
        verbose_name_plural = '审批步骤'
        unique_together = ['flow', 'level']
        ordering = ['flow', 'order']

    def __str__(self):
        return f'{self.flow.name} - {self.name} ({self.get_level_display()})'

    def can_approve(self, user):
        if not user.is_authenticated:
            return False
        
        if self.approver:
            return user == self.approver
        
        if self.approver_role:
            if user.role != self.approver_role:
                return False
        
        if self.approver_department:
            if user.department != self.approver_department:
                return False
        
        return True

    def get_next_step(self):
        next_steps = ApprovalStep.objects.filter(
            flow=self.flow,
            order__gt=self.order,
            is_active=True
        ).order_by('order')
        return next_steps.first()

    def get_prev_step(self):
        prev_steps = ApprovalStep.objects.filter(
            flow=self.flow,
            order__lt=self.order,
            is_active=True
        ).order_by('-order')
        return prev_steps.first()


class ApprovalRecord(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')
    
    flow = models.ForeignKey(
        ApprovalFlow,
        on_delete=models.CASCADE,
        verbose_name='审批流程',
        related_name='records'
    )
    current_step = models.ForeignKey(
        ApprovalStep,
        on_delete=models.SET_NULL,
        verbose_name='当前步骤',
        blank=True,
        null=True,
        related_name='current_records'
    )
    status = models.CharField(
        '状态',
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.PENDING
    )
    
    requester = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='申请人',
        blank=True,
        null=True,
        related_name='requested_approvals'
    )
    requested_at = models.DateTimeField('申请时间', default=timezone.now)
    
    completed_at = models.DateTimeField('完成时间', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '审批记录'
        verbose_name_plural = '审批记录'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
        ]

    def __str__(self):
        return f'{self.flow.name} - {self.get_status_display()} ({self.id})'

    @property
    def is_pending(self):
        return self.status == ApprovalStatus.PENDING

    @property
    def is_approved(self):
        return self.status == ApprovalStatus.APPROVED

    @property
    def is_rejected(self):
        return self.status == ApprovalStatus.REJECTED

    def can_user_approve(self, user):
        if self.status not in [ApprovalStatus.PENDING, ApprovalStatus.IN_PROGRESS]:
            return False
        if not self.current_step:
            return False
        return self.current_step.can_approve(user)

    def get_user_available_actions(self, user):
        actions = []
        if self.can_user_approve(user):
            actions.append('approve')
            actions.append('reject')
        if self.requester == user and self.status == ApprovalStatus.PENDING:
            actions.append('cancel')
        return actions

    def approve(self, user, comment=''):
        if not self.can_user_approve(user):
            return False, '您没有权限审批此申请'
        
        step = self.current_step
        
        ApprovalAction.objects.create(
            record=self,
            step=step,
            action='approve',
            user=user,
            comment=comment
        )
        
        next_step = step.get_next_step()
        
        if next_step:
            self.current_step = next_step
            self.status = ApprovalStatus.IN_PROGRESS
            self.save(update_fields=['current_step', 'status', 'updated_at'])
            return True, '已通过，进入下一步审批'
        else:
            self.status = ApprovalStatus.APPROVED
            self.completed_at = timezone.now()
            self.save(update_fields=['status', 'completed_at', 'updated_at'])
            return True, '审批已全部通过'

    def reject(self, user, comment=''):
        if not self.can_user_approve(user):
            return False, '您没有权限驳回此申请'
        
        step = self.current_step
        
        ApprovalAction.objects.create(
            record=self,
            step=step,
            action='reject',
            user=user,
            comment=comment
        )
        
        self.status = ApprovalStatus.REJECTED
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'completed_at', 'updated_at'])
        
        return True, '申请已驳回'

    def cancel(self, user):
        if self.requester != user:
            return False, '只能取消自己的申请'
        
        if self.status != ApprovalStatus.PENDING:
            return False, '只有待审批状态可以取消'
        
        ApprovalAction.objects.create(
            record=self,
            step=self.current_step,
            action='cancel',
            user=user,
            comment='用户取消申请'
        )
        
        self.status = ApprovalStatus.CANCELLED
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'completed_at', 'updated_at'])
        
        return True, '申请已取消'

    def get_approval_history(self):
        return self.actions.order_by('created_at')


class ApprovalAction(models.Model):
    ACTION_CHOICES = [
        ('approve', '通过'),
        ('reject', '驳回'),
        ('cancel', '取消'),
        ('transfer', '转交'),
    ]

    record = models.ForeignKey(
        ApprovalRecord,
        on_delete=models.CASCADE,
        verbose_name='审批记录',
        related_name='actions'
    )
    step = models.ForeignKey(
        ApprovalStep,
        on_delete=models.SET_NULL,
        verbose_name='审批步骤',
        blank=True,
        null=True,
        related_name='actions'
    )
    action = models.CharField(
        '操作类型',
        max_length=20,
        choices=ACTION_CHOICES
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='操作人',
        blank=True,
        null=True,
        related_name='approval_actions'
    )
    comment = models.TextField('审批意见', blank=True, null=True)
    created_at = models.DateTimeField('操作时间', auto_now_add=True)

    class Meta:
        verbose_name = '审批操作'
        verbose_name_plural = '审批操作'
        ordering = ['created_at']

    def __str__(self):
        return f'{self.user.get_full_name() if self.user else "系统"} - {self.get_action_display()} ({self.created_at})'

    @property
    def is_approve(self):
        return self.action == 'approve'

    @property
    def is_reject(self):
        return self.action == 'reject'
