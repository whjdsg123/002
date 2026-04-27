from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from accounts.models import Department
from curriculum.models import CourseOffering, Semester


class RoomType(models.TextChoices):
    CLASSROOM = 'classroom', _('普通教室')
    LABORATORY = 'laboratory', _('实验室')
    MULTIMEDIA = 'multimedia', _('多媒体教室')
    AUDITORIUM = 'auditorium', _('报告厅')
    OFFICE = 'office', _('办公室')


class TimeSlot(models.Model):
    DAY_CHOICES = [
        (1, '星期一'),
        (2, '星期二'),
        (3, '星期三'),
        (4, '星期四'),
        (5, '星期五'),
        (6, '星期六'),
        (7, '星期日'),
    ]

    day_of_week = models.IntegerField('星期', choices=DAY_CHOICES)
    period = models.IntegerField('节次')
    start_time = models.TimeField('开始时间')
    end_time = models.TimeField('结束时间')
    description = models.CharField('时段描述', max_length=50, blank=True, null=True)

    class Meta:
        verbose_name = '时间槽'
        verbose_name_plural = '时间槽'
        unique_together = ['day_of_week', 'period']
        ordering = ['day_of_week', 'period']

    def __str__(self):
        return f'{self.get_day_of_week_display()} 第{self.period}节 ({self.start_time}-{self.end_time})'


class Room(models.Model):
    building = models.CharField('教学楼', max_length=50)
    room_number = models.CharField('房间号', max_length=20)
    name = models.CharField('房间名称', max_length=100, blank=True, null=True)
    room_type = models.CharField(
        '房间类型',
        max_length=20,
        choices=RoomType.choices,
        default=RoomType.CLASSROOM
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        verbose_name='管理院系',
        blank=True,
        null=True,
        related_name='rooms'
    )
    capacity = models.IntegerField('容量(人数)', default=0)
    has_projector = models.BooleanField('有投影仪', default=False)
    has_whiteboard = models.BooleanField('有白板', default=True)
    has_computer = models.BooleanField('有电脑', default=False)
    has_sound_system = models.BooleanField('有音响设备', default=False)
    is_active = models.BooleanField('是否可用', default=True)
    description = models.TextField('描述', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '教室'
        verbose_name_plural = '教室'
        unique_together = ['building', 'room_number']
        ordering = ['building', 'room_number']

    def __str__(self):
        return f'{self.building}{self.room_number} - {self.name or self.get_room_type_display()}'

    @property
    def full_name(self):
        return f'{self.building}{self.room_number}'


class Schedule(models.Model):
    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='schedules'
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        verbose_name='教室',
        related_name='schedules'
    )
    time_slot = models.ForeignKey(
        TimeSlot,
        on_delete=models.CASCADE,
        verbose_name='时间槽',
        related_name='schedules'
    )
    start_week = models.IntegerField('开始周次', default=1)
    end_week = models.IntegerField('结束周次', default=16)
    week_pattern = models.CharField(
        '周次模式',
        max_length=20,
        default='all',
        choices=[
            ('all', '每周'),
            ('odd', '单周'),
            ('even', '双周'),
        ]
    )
    is_locked = models.BooleanField('是否锁定', default=False)
    locked_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        verbose_name='锁定人',
        blank=True,
        null=True
    )
    locked_at = models.DateTimeField('锁定时间', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '排课'
        verbose_name_plural = '排课'
        ordering = ['course_offering', 'time_slot']

    def __str__(self):
        return f'{self.course_offering} - {self.room.full_name} - {self.time_slot}'

    def clean(self):
        if self.start_week > self.end_week:
            raise ValidationError('开始周次不能大于结束周次')
        super().clean()

    def check_conflict(self, exclude_self=False):
        conflicts = Schedule.objects.filter(
            room=self.room,
            time_slot=self.time_slot,
            course_offering__semester=self.course_offering.semester,
            start_week__lte=self.end_week,
            end_week__gte=self.start_week,
            week_pattern=self.week_pattern if self.week_pattern != 'all' else ['all', 'odd', 'even']
        )
        if exclude_self:
            conflicts = conflicts.exclude(pk=self.pk)
        return conflicts.exists()

    def get_conflicting_schedules(self, exclude_self=False):
        conflicts = Schedule.objects.filter(
            room=self.room,
            time_slot=self.time_slot,
            course_offering__semester=self.course_offering.semester,
            start_week__lte=self.end_week,
            end_week__gte=self.start_week
        )
        if exclude_self:
            conflicts = conflicts.exclude(pk=self.pk)
        return conflicts


class RoomLock(models.Model):
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        verbose_name='教室',
        related_name='locks'
    )
    time_slot = models.ForeignKey(
        TimeSlot,
        on_delete=models.CASCADE,
        verbose_name='时间槽',
        related_name='room_locks'
    )
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        verbose_name='学期',
        related_name='room_locks'
    )
    start_week = models.IntegerField('开始周次')
    end_week = models.IntegerField('结束周次')
    week_pattern = models.CharField(
        '周次模式',
        max_length=20,
        default='all',
        choices=[('all', '每周'), ('odd', '单周'), ('even', '双周')]
    )
    reason = models.TextField('锁定原因')
    locked_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        verbose_name='锁定人',
        null=True,
        blank=True
    )
    is_active = models.BooleanField('是否有效', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '教室锁定'
        verbose_name_plural = '教室锁定'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.room.full_name} - {self.time_slot} ({self.semester.name}) 已锁定'


class ScheduleChange(models.Model):
    STATUS_CHOICES = [
        ('pending', '待审批'),
        ('approved', '已批准'),
        ('rejected', '已驳回'),
        ('cancelled', '已取消'),
    ]

    CHANGE_TYPE_CHOICES = [
        ('room', '更换教室'),
        ('time', '更换时间'),
        ('both', '更换教室和时间'),
        ('cancel', '取消课程'),
    ]

    schedule = models.ForeignKey(
        Schedule,
        on_delete=models.CASCADE,
        verbose_name='原排课',
        related_name='changes'
    )
    change_type = models.CharField('调课类型', max_length=20, choices=CHANGE_TYPE_CHOICES)
    new_room = models.ForeignKey(
        Room,
        on_delete=models.SET_NULL,
        verbose_name='新教室',
        blank=True,
        null=True,
        related_name='schedule_changes'
    )
    new_time_slot = models.ForeignKey(
        TimeSlot,
        on_delete=models.SET_NULL,
        verbose_name='新时间槽',
        blank=True,
        null=True,
        related_name='schedule_changes'
    )
    new_start_week = models.IntegerField('新开始周次', blank=True, null=True)
    new_end_week = models.IntegerField('新结束周次', blank=True, null=True)
    new_week_pattern = models.CharField(
        '新周次模式',
        max_length=20,
        blank=True,
        null=True,
        choices=[('all', '每周'), ('odd', '单周'), ('even', '双周')]
    )
    reason = models.TextField('调课原因')
    requested_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        verbose_name='申请人',
        related_name='requested_changes'
    )
    status = models.CharField(
        '状态',
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending'
    )
    processed_by = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        verbose_name='处理人',
        blank=True,
        null=True,
        related_name='processed_changes'
    )
    processed_at = models.DateTimeField('处理时间', blank=True, null=True)
    reject_reason = models.TextField('驳回原因', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '调课申请'
        verbose_name_plural = '调课申请'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.schedule.course_offering} - {self.get_change_type_display()} ({self.get_status_display()})'

    def check_resource_availability(self):
        if self.change_type == 'cancel':
            return True, []

        conflicts = []
        if self.new_room or self.new_time_slot:
            room = self.new_room if self.new_room else self.schedule.room
            time_slot = self.new_time_slot if self.new_time_slot else self.schedule.time_slot
            start_week = self.new_start_week if self.new_start_week else self.schedule.start_week
            end_week = self.new_end_week if self.new_end_week else self.schedule.end_week
            week_pattern = self.new_week_pattern if self.new_week_pattern else self.schedule.week_pattern

            conflict_schedules = Schedule.objects.filter(
                room=room,
                time_slot=time_slot,
                course_offering__semester=self.schedule.course_offering.semester,
                start_week__lte=end_week,
                end_week__gte=start_week
            ).exclude(pk=self.schedule.pk)

            if conflict_schedules.exists():
                for s in conflict_schedules:
                    conflicts.append(f'冲突: {s.course_offering.course.name} ({s.time_slot}) in {s.room.full_name}')

            conflict_locks = RoomLock.objects.filter(
                room=room,
                time_slot=time_slot,
                semester=self.schedule.course_offering.semester,
                start_week__lte=end_week,
                end_week__gte=start_week,
                is_active=True
            )

            if conflict_locks.exists():
                for lock in conflict_locks:
                    conflicts.append(f'教室已锁定: {lock.reason}')

        return len(conflicts) == 0, conflicts
