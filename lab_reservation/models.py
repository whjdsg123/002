from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from accounts.models import Department, User


class LabType(models.TextChoices):
    PHYSICS = 'physics', _('物理实验室')
    CHEMISTRY = 'chemistry', _('化学实验室')
    COMPUTER = 'computer', _('计算机实验室')
    ELECTRONICS = 'electronics', _('电子实验室')
    MECHANICAL = 'mechanical', _('机械实验室')
    TRAINING = 'training', _('实训室')
    OTHER = 'other', _('其他')


class ReservationStatus(models.TextChoices):
    PENDING = 'pending', _('待审批')
    APPROVED = 'approved', _('已通过')
    REJECTED = 'rejected', _('已驳回')
    CANCELLED = 'cancelled', _('已取消')
    COMPLETED = 'completed', _('已完成')
    IN_PROGRESS = 'in_progress', _('进行中')


class CheckInStatus(models.TextChoices):
    NOT_CHECKED = 'not_checked', _('未签到')
    CHECKED_IN = 'checked_in', _('已签到')
    CHECKED_OUT = 'checked_out', _('已签退')
    NO_SHOW = 'no_show', _('未到')


class Lab(models.Model):
    name = models.CharField('实验室名称', max_length=100)
    code = models.CharField('实验室编号', max_length=20, unique=True)
    lab_type = models.CharField(
        '实验室类型',
        max_length=20,
        choices=LabType.choices,
        default=LabType.COMPUTER
    )
    building = models.CharField('所在楼', max_length=50)
    floor = models.IntegerField('楼层')
    room_number = models.CharField('房间号', max_length=20)
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        verbose_name='管理院系',
        blank=True,
        null=True,
        related_name='labs'
    )
    manager = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='管理员',
        blank=True,
        null=True,
        related_name='managed_labs'
    )
    capacity = models.IntegerField('容纳人数', default=0)
    computer_count = models.IntegerField('电脑数量', default=0)
    has_projector = models.BooleanField('有投影仪', default=False)
    has_whiteboard = models.BooleanField('有白板', default=True)
    has_sound_system = models.BooleanField('有音响', default=False)
    
    requires_approval = models.BooleanField('需要审批', default=True)
    approval_level = models.IntegerField(
        '审批级别',
        default=1,
        choices=[(1, '实验室管理员'), (2, '院系'), (3, '教务处')]
    )
    
    is_active = models.BooleanField('是否可用', default=True)
    description = models.TextField('描述', blank=True, null=True)
    equipment_list = models.TextField('设备清单', blank=True, null=True)
    safety_rules = models.TextField('安全规则', blank=True, null=True)
    
    qr_code = models.ImageField('二维码', upload_to='lab_qrcodes/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '实验室'
        verbose_name_plural = '实验室'
        ordering = ['building', 'room_number']

    def __str__(self):
        return f'{self.code} - {self.name} ({self.building}{self.room_number})'

    @property
    def full_location(self):
        return f'{self.building}{self.floor}楼{self.room_number}室'

    def generate_qr_code(self):
        from core.utils import generate_qr_code
        
        qr_data = f'lab:{self.id}:{self.code}:{self.name}'
        
        qr_image = generate_qr_code(qr_data, size=300)
        if qr_image:
            self.qr_code.save(f'lab_{self.code}_qr.png', qr_image, save=False)
            return True
        return False

    def save(self, *args, **kwargs):
        if not self.qr_code:
            self.generate_qr_code()
        super().save(*args, **kwargs)


class LabTimeSlot(models.Model):
    DAY_CHOICES = [
        (1, '星期一'),
        (2, '星期二'),
        (3, '星期三'),
        (4, '星期四'),
        (5, '星期五'),
        (6, '星期六'),
        (7, '星期日'),
    ]

    lab = models.ForeignKey(
        Lab,
        on_delete=models.CASCADE,
        verbose_name='实验室',
        related_name='time_slots'
    )
    day_of_week = models.IntegerField('星期', choices=DAY_CHOICES)
    start_time = models.TimeField('开始时间')
    end_time = models.TimeField('结束时间')
    is_available = models.BooleanField('是否可用', default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '实验室时段'
        verbose_name_plural = '实验室时段'
        unique_together = ['lab', 'day_of_week', 'start_time', 'end_time']
        ordering = ['day_of_week', 'start_time']

    def __str__(self):
        return f'{self.lab.name} - {self.get_day_of_week_display()} {self.start_time}-{self.end_time}'


class Reservation(models.Model):
    lab = models.ForeignKey(
        Lab,
        on_delete=models.CASCADE,
        verbose_name='实验室',
        related_name='reservations'
    )
    requester = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='预约人',
        related_name='reservations'
    )
    
    purpose = models.CharField('使用目的', max_length=200)
    expected_people = models.IntegerField('预计人数', default=1)
    description = models.TextField('备注说明', blank=True, null=True)
    
    date = models.DateField('使用日期')
    start_time = models.TimeField('开始时间')
    end_time = models.TimeField('结束时间')
    
    status = models.CharField(
        '状态',
        max_length=20,
        choices=ReservationStatus.choices,
        default=ReservationStatus.PENDING
    )
    
    check_in_status = models.CharField(
        '签到状态',
        max_length=20,
        choices=CheckInStatus.choices,
        default=CheckInStatus.NOT_CHECKED
    )
    check_in_time = models.DateTimeField('签到时间', blank=True, null=True)
    check_out_time = models.DateTimeField('签退时间', blank=True, null=True)
    actual_duration = models.DurationField('实际使用时长', blank=True, null=True)
    
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='审批人',
        blank=True,
        null=True,
        related_name='approved_reservations'
    )
    approved_at = models.DateTimeField('审批时间', blank=True, null=True)
    reject_reason = models.TextField('驳回原因', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '实验室预约'
        verbose_name_plural = '实验室预约'
        ordering = ['-date', '-start_time']

    def __str__(self):
        return f'{self.lab.name} - {self.requester.get_full_name()} - {self.date} {self.start_time}-{self.end_time}'

    def clean(self):
        if self.start_time >= self.end_time:
            raise ValidationError('开始时间必须早于结束时间')
        super().clean()

    def check_conflict(self, exclude_self=False):
        conflicts = Reservation.objects.filter(
            lab=self.lab,
            date=self.date,
            status__in=[ReservationStatus.APPROVED, ReservationStatus.IN_PROGRESS],
            start_time__lt=self.end_time,
            end_time__gt=self.start_time
        )
        if exclude_self:
            conflicts = conflicts.exclude(pk=self.pk)
        return conflicts.exists()

    def get_conflicting_reservations(self, exclude_self=False):
        conflicts = Reservation.objects.filter(
            lab=self.lab,
            date=self.date,
            status__in=[ReservationStatus.APPROVED, ReservationStatus.IN_PROGRESS],
            start_time__lt=self.end_time,
            end_time__gt=self.start_time
        )
        if exclude_self:
            conflicts = conflicts.exclude(pk=self.pk)
        return conflicts

    def calculate_actual_duration(self):
        if self.check_in_time and self.check_out_time:
            return self.check_out_time - self.check_in_time
        return None

    def check_in(self, user=None):
        from django.utils import timezone
        
        if self.status != ReservationStatus.APPROVED:
            return False, '只有已通过的预约可以签到'
        
        if self.check_in_status == CheckInStatus.CHECKED_IN:
            return False, '已签到'
        
        if self.check_in_status == CheckInStatus.CHECKED_OUT:
            return False, '已签退'
        
        now = timezone.now()
        today = now.date()
        
        if today != self.date:
            return False, '非预约日期'
        
        self.check_in_status = CheckInStatus.CHECKED_IN
        self.check_in_time = now
        self.status = ReservationStatus.IN_PROGRESS
        self.save(update_fields=['check_in_status', 'check_in_time', 'status'])
        
        if user:
            try:
                participant = self.participants.get(user=user)
                participant.check_in_status = CheckInStatus.CHECKED_IN
                participant.check_in_time = now
                participant.save(update_fields=['check_in_status', 'check_in_time'])
            except ReservationParticipant.DoesNotExist:
                pass
        
        return True, '签到成功'

    def check_out(self, user=None):
        from django.utils import timezone
        
        if self.check_in_status != CheckInStatus.CHECKED_IN:
            return False, '未签到'
        
        now = timezone.now()
        
        self.check_in_status = CheckInStatus.CHECKED_OUT
        self.check_out_time = now
        self.actual_duration = self.calculate_actual_duration()
        self.status = ReservationStatus.COMPLETED
        self.save(update_fields=['check_in_status', 'check_out_time', 'actual_duration', 'status'])
        
        if user:
            try:
                participant = self.participants.get(user=user)
                participant.check_in_status = CheckInStatus.CHECKED_OUT
                participant.check_out_time = now
                participant.save(update_fields=['check_in_status', 'check_out_time'])
            except ReservationParticipant.DoesNotExist:
                pass
        
        return True, '签退成功'

    @property
    def qr_code_data(self):
        return f'reservation:{self.id}:{self.lab.id}:{self.date}:{self.start_time}'

    def generate_checkin_qr_code(self):
        from core.utils import generate_qr_code
        from django.core.files.base import ContentFile
        
        qr_data = self.qr_code_data
        qr_image = generate_qr_code(qr_data, size=200)
        
        if qr_image:
            return qr_image
        return None


class ReservationParticipant(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        verbose_name='预约',
        related_name='participants'
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='参与者',
        related_name='reservation_participations'
    )
    check_in_status = models.CharField(
        '签到状态',
        max_length=20,
        choices=CheckInStatus.choices,
        default=CheckInStatus.NOT_CHECKED
    )
    check_in_time = models.DateTimeField('签到时间', blank=True, null=True)
    check_out_time = models.DateTimeField('签退时间', blank=True, null=True)
    
    class Meta:
        verbose_name = '预约参与者'
        verbose_name_plural = '预约参与者'
        unique_together = ['reservation', 'user']

    def __str__(self):
        return f'{self.user.get_full_name()} - {self.reservation}'


class LabEquipment(models.Model):
    lab = models.ForeignKey(
        Lab,
        on_delete=models.CASCADE,
        verbose_name='实验室',
        related_name='equipments'
    )
    name = models.CharField('设备名称', max_length=100)
    model = models.CharField('型号', max_length=100, blank=True, null=True)
    serial_number = models.CharField('序列号', max_length=100, blank=True, null=True)
    quantity = models.IntegerField('数量', default=1)
    status = models.CharField(
        '状态',
        max_length=20,
        choices=[('available', '可用'), ('in_use', '使用中'), ('maintenance', '维护中'), ('damaged', '损坏')],
        default='available'
    )
    description = models.TextField('描述', blank=True, null=True)
    purchase_date = models.DateField('购买日期', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '实验室设备'
        verbose_name_plural = '实验室设备'
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.lab.name})'


class MaintenanceRecord(models.Model):
    lab = models.ForeignKey(
        Lab,
        on_delete=models.CASCADE,
        verbose_name='实验室',
        related_name='maintenance_records'
    )
    equipment = models.ForeignKey(
        LabEquipment,
        on_delete=models.SET_NULL,
        verbose_name='设备',
        blank=True,
        null=True,
        related_name='maintenance_records'
    )
    maintenance_type = models.CharField(
        '维护类型',
        max_length=20,
        choices=[('routine', '例行检查'), ('repair', '维修'), ('upgrade', '升级')]
    )
    description = models.TextField('维护内容')
    technician = models.CharField('维护人员', max_length=100, blank=True, null=True)
    start_date = models.DateField('开始日期')
    end_date = models.DateField('结束日期', blank=True, null=True)
    cost = models.DecimalField('费用', max_digits=10, decimal_places=2, blank=True, null=True)
    notes = models.TextField('备注', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '维护记录'
        verbose_name_plural = '维护记录'
        ordering = ['-start_date']

    def __str__(self):
        return f'{self.lab.name} - {self.get_maintenance_type_display()}'
