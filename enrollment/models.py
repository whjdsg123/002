from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from accounts.models import User, Class as StudentClass
from curriculum.models import CourseOffering, Semester


class EnrollmentStatus(models.TextChoices):
    ENROLLED = 'enrolled', _('已选')
    DROPPED = 'dropped', _('已退')
    PENDING = 'pending', _('待确认')
    CANCELLED = 'cancelled', _('已取消')


class Enrollment(models.Model):
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='学生',
        related_name='enrollments'
    )
    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='enrollments'
    )
    student_class = models.ForeignKey(
        StudentClass,
        on_delete=models.SET_NULL,
        verbose_name='班级',
        blank=True,
        null=True,
        related_name='enrollments'
    )
    status = models.CharField(
        '选课状态',
        max_length=20,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ENROLLED
    )
    grade = models.DecimalField(
        '成绩',
        max_digits=5,
        decimal_places=1,
        blank=True,
        null=True
    )
    grade_points = models.DecimalField(
        '绩点',
        max_digits=3,
        decimal_places=1,
        blank=True,
        null=True
    )
    is_archived = models.BooleanField('是否归档', default=False)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '选课记录'
        verbose_name_plural = '选课记录'
        unique_together = ['student', 'course_offering']
        ordering = ['-enrolled_at']

    def __str__(self):
        return f'{self.student.get_full_name()} - {self.course_offering} ({self.get_status_display()})'

    def clean(self):
        if not self.student.is_student:
            raise ValidationError('只有学生可以选课')
        super().clean()

    def calculate_grade_points(self):
        if self.grade is None:
            return None
        
        if self.grade >= 90:
            return 4.0
        elif self.grade >= 85:
            return 3.7
        elif self.grade >= 82:
            return 3.3
        elif self.grade >= 78:
            return 3.0
        elif self.grade >= 75:
            return 2.7
        elif self.grade >= 72:
            return 2.3
        elif self.grade >= 68:
            return 2.0
        elif self.grade >= 64:
            return 1.5
        elif self.grade >= 60:
            return 1.0
        else:
            return 0.0

    def save(self, *args, **kwargs):
        if self.grade is not None:
            self.grade_points = self.calculate_grade_points()
        super().save(*args, **kwargs)

    def check_time_conflict(self):
        if self.status != EnrollmentStatus.ENROLLED:
            return [], []
        
        current_enrollments = Enrollment.objects.filter(
            student=self.student,
            status=EnrollmentStatus.ENROLLED,
            course_offering__semester=self.course_offering.semester
        ).exclude(pk=self.pk)

        conflicts = []
        conflict_courses = []
        
        current_schedules = self.course_offering.schedules.all()
        
        for enrollment in current_enrollments:
            other_schedules = enrollment.course_offering.schedules.all()
            
            for s1 in current_schedules:
                for s2 in other_schedules:
                    if s1.time_slot == s2.time_slot:
                        if s1.start_week <= s2.end_week and s1.end_week >= s2.start_week:
                            if s1.week_pattern == s2.week_pattern or s1.week_pattern == 'all' or s2.week_pattern == 'all':
                                conflict = f'时间冲突: {s1.time_slot} 周{s1.start_week}-{s1.end_week}与{s2.start_week}-{s2.end_week}'
                                conflicts.append(conflict)
                                if enrollment.course_offering not in conflict_courses:
                                    conflict_courses.append(enrollment.course_offering)

        return conflicts, conflict_courses

    def check_prerequisites(self):
        course = self.course_offering.course
        prerequisites = course.prerequisites.all()
        
        if not prerequisites.exists():
            return True, []
        
        failed_prereqs = []
        
        for prereq in prerequisites:
            passed = Enrollment.objects.filter(
                student=self.student,
                course_offering__course=prereq,
                status=EnrollmentStatus.ENROLLED,
                grade__gte=60
            ).exists()
            
            if not passed:
                failed_prereqs.append(prereq.name)
        
        return len(failed_prereqs) == 0, failed_prereqs


class EnrollmentCart(models.Model):
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='学生',
        related_name='enrollment_cart'
    )
    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='in_carts'
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '选课购物车'
        verbose_name_plural = '选课购物车'
        unique_together = ['student', 'course_offering']
        ordering = ['-added_at']

    def __str__(self):
        return f'{self.student.get_full_name()} - {self.course_offering}'


class DropRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', '待审批'),
        ('approved', '已批准'),
        ('rejected', '已驳回'),
    ]

    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        verbose_name='选课记录',
        related_name='drop_requests'
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='学生',
        related_name='drop_requests'
    )
    reason = models.TextField('退课原因')
    status = models.CharField(
        '状态',
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending'
    )
    processed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='处理人',
        blank=True,
        null=True,
        related_name='processed_drop_requests'
    )
    processed_at = models.DateTimeField('处理时间', blank=True, null=True)
    reject_reason = models.TextField('驳回原因', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '退课申请'
        verbose_name_plural = '退课申请'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.student.get_full_name()} - {self.enrollment.course_offering} ({self.get_status_display()})'


class CourseSelectionWindow(models.Model):
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        verbose_name='学期',
        related_name='selection_windows'
    )
    name = models.CharField('窗口名称', max_length=100)
    start_time = models.DateTimeField('开始时间')
    end_time = models.DateTimeField('结束时间')
    description = models.TextField('描述', blank=True, null=True)
    is_active = models.BooleanField('是否启用', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '选课时间窗口'
        verbose_name_plural = '选课时间窗口'
        ordering = ['-start_time']

    def __str__(self):
        return f'{self.semester.name} - {self.name}'

    @property
    def is_open(self):
        from django.utils import timezone
        now = timezone.now()
        return self.is_active and self.start_time <= now <= self.end_time

    @property
    def status(self):
        from django.utils import timezone
        now = timezone.now()
        if not self.is_active:
            return 'inactive'
        if now < self.start_time:
            return 'upcoming'
        if now > self.end_time:
            return 'closed'
        return 'open'

    @classmethod
    def get_current_window(cls, semester=None):
        from django.utils import timezone
        now = timezone.now()
        
        if semester:
            windows = cls.objects.filter(
                semester=semester,
                is_active=True,
                start_time__lte=now,
                end_time__gte=now
            )
        else:
            windows = cls.objects.filter(
                is_active=True,
                start_time__lte=now,
                end_time__gte=now
            )
        
        return windows.first()

    @classmethod
    def can_enroll(cls, semester=None):
        window = cls.get_current_window(semester)
        return window is not None

    @classmethod
    def check_enrollment_allowed(cls, semester=None):
        from django.utils import timezone
        now = timezone.now()
        
        if semester:
            if semester.enrollment_start and semester.enrollment_end:
                if not (semester.enrollment_start <= now.date() <= semester.enrollment_end):
                    return False, f'选课不在有效时间内（{semester.enrollment_start} 至 {semester.enrollment_end}）'
            
            windows = cls.objects.filter(
                semester=semester,
                is_active=True,
                start_time__lte=now,
                end_time__gte=now
            )
            if not windows.exists():
                upcoming = cls.objects.filter(
                    semester=semester,
                    is_active=True,
                    start_time__gt=now
                ).order_by('start_time').first()
                if upcoming:
                    return False, f'选课窗口尚未开放，将于 {upcoming.start_time} 开始'
                return False, '当前没有开放的选课窗口'
        else:
            windows = cls.objects.filter(
                is_active=True,
                start_time__lte=now,
                end_time__gte=now
            )
            if not windows.exists():
                return False, '当前没有开放的选课窗口'
        
        return True, None
