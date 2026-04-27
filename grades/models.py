from django.db import models
from django.utils.translation import gettext_lazy as _
from accounts.models import User
from curriculum.models import CourseOffering, Semester
from enrollment.models import Enrollment


class GradeType(models.TextChoices):
    NORMAL = 'normal', _('正常考试')
    MAKEUP = 'makeup', _('补考')
    RETAKE = 'retake', _('重修')


class GradeStatus(models.TextChoices):
    DRAFT = 'draft', _('草稿')
    SUBMITTED = 'submitted', _('已提交')
    APPROVED = 'approved', _('已审核')
    ARCHIVED = 'archived', _('已归档')
    REJECTED = 'rejected', _('已驳回')


class GradeRecord(models.Model):
    enrollment = models.ForeignKey(
        Enrollment,
        on_delete=models.CASCADE,
        verbose_name='选课记录',
        related_name='grade_records'
    )
    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='grade_records'
    )
    student = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='学生',
        related_name='grade_records'
    )
    grade_type = models.CharField(
        '成绩类型',
        max_length=20,
        choices=GradeType.choices,
        default=GradeType.NORMAL
    )
    usual_score = models.DecimalField(
        '平时成绩',
        max_digits=5,
        decimal_places=1,
        blank=True,
        null=True
    )
    midterm_score = models.DecimalField(
        '期中成绩',
        max_digits=5,
        decimal_places=1,
        blank=True,
        null=True
    )
    final_score = models.DecimalField(
        '期末成绩',
        max_digits=5,
        decimal_places=1,
        blank=True,
        null=True
    )
    practice_score = models.DecimalField(
        '实践成绩',
        max_digits=5,
        decimal_places=1,
        blank=True,
        null=True
    )
    experiment_score = models.DecimalField(
        '实验成绩',
        max_digits=5,
        decimal_places=1,
        blank=True,
        null=True
    )
    total_score = models.DecimalField(
        '总成绩',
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
    is_pass = models.BooleanField('是否及格', default=False)
    status = models.CharField(
        '状态',
        max_length=20,
        choices=GradeStatus.choices,
        default=GradeStatus.DRAFT
    )
    submitted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='提交人',
        blank=True,
        null=True,
        related_name='submitted_grades'
    )
    submitted_at = models.DateTimeField('提交时间', blank=True, null=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='审核人',
        blank=True,
        null=True,
        related_name='approved_grades'
    )
    approved_at = models.DateTimeField('审核时间', blank=True, null=True)
    archived_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='归档人',
        blank=True,
        null=True,
        related_name='archived_grades'
    )
    archived_at = models.DateTimeField('归档时间', blank=True, null=True)
    reject_reason = models.TextField('驳回原因', blank=True, null=True)
    remarks = models.TextField('备注', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '成绩记录'
        verbose_name_plural = '成绩记录'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.student.get_full_name()} - {self.course_offering.course.name} ({self.total_score or "未录入"})'

    def calculate_total_score(self, weights=None):
        if weights is None:
            weights = {
                'usual': 0.3,
                'midterm': 0.2,
                'final': 0.5,
                'practice': 0,
                'experiment': 0,
            }
        
        total = 0
        if self.usual_score is not None:
            total += self.usual_score * weights.get('usual', 0.3)
        if self.midterm_score is not None:
            total += self.midterm_score * weights.get('midterm', 0.2)
        if self.final_score is not None:
            total += self.final_score * weights.get('final', 0.5)
        if self.practice_score is not None:
            total += self.practice_score * weights.get('practice', 0)
        if self.experiment_score is not None:
            total += self.experiment_score * weights.get('experiment', 0)
        
        return round(total, 1) if total > 0 else None

    def calculate_grade_points(self):
        if self.total_score is None:
            return None
        
        if self.total_score >= 90:
            return 4.0
        elif self.total_score >= 85:
            return 3.7
        elif self.total_score >= 82:
            return 3.3
        elif self.total_score >= 78:
            return 3.0
        elif self.total_score >= 75:
            return 2.7
        elif self.total_score >= 72:
            return 2.3
        elif self.total_score >= 68:
            return 2.0
        elif self.total_score >= 64:
            return 1.5
        elif self.total_score >= 60:
            return 1.0
        else:
            return 0.0

    def save(self, *args, **kwargs):
        if self.total_score is None:
            self.total_score = self.calculate_total_score()
        
        if self.total_score is not None:
            self.grade_points = self.calculate_grade_points()
            self.is_pass = self.total_score >= 60
        
        super().save(*args, **kwargs)


class GradeWeight(models.Model):
    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='grade_weights'
    )
    usual_weight = models.DecimalField('平时成绩权重', max_digits=3, decimal_places=2, default=0.30)
    midterm_weight = models.DecimalField('期中成绩权重', max_digits=3, decimal_places=2, default=0.20)
    final_weight = models.DecimalField('期末成绩权重', max_digits=3, decimal_places=2, default=0.50)
    practice_weight = models.DecimalField('实践成绩权重', max_digits=3, decimal_places=2, default=0.00)
    experiment_weight = models.DecimalField('实验成绩权重', max_digits=3, decimal_places=2, default=0.00)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='设置人',
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '成绩权重'
        verbose_name_plural = '成绩权重'
        unique_together = ['course_offering']

    def __str__(self):
        return f'{self.course_offering} - 成绩权重设置'

    def clean(self):
        total = (self.usual_weight + self.midterm_weight + self.final_weight + 
                 self.practice_weight + self.experiment_weight)
        if total != 1.0:
            from django.core.exceptions import ValidationError
            raise ValidationError('所有成绩权重之和必须等于1.0')


class GradeArchive(models.Model):
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        verbose_name='学期',
        related_name='grade_archives'
    )
    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='grade_archives'
    )
    archive_file = models.FileField('归档文件', upload_to='grade_archives/')
    grade_count = models.IntegerField('成绩数量', default=0)
    archived_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='归档人',
        blank=True,
        null=True
    )
    description = models.TextField('描述', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '成绩归档'
        verbose_name_plural = '成绩归档'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.course_offering.course.name} - {self.semester.name} 成绩归档'


class GradeChangeRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', '待审批'),
        ('approved', '已批准'),
        ('rejected', '已驳回'),
    ]

    grade_record = models.ForeignKey(
        GradeRecord,
        on_delete=models.CASCADE,
        verbose_name='成绩记录',
        related_name='change_requests'
    )
    original_usual_score = models.DecimalField('原平时成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    original_midterm_score = models.DecimalField('原期中成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    original_final_score = models.DecimalField('原期末成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    original_total_score = models.DecimalField('原总成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    new_usual_score = models.DecimalField('新平时成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    new_midterm_score = models.DecimalField('新期中成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    new_final_score = models.DecimalField('新期末成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    new_total_score = models.DecimalField('新总成绩', max_digits=5, decimal_places=1, blank=True, null=True)
    reason = models.TextField('修改原因')
    requested_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='申请人',
        related_name='grade_change_requests'
    )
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
        related_name='processed_grade_changes'
    )
    processed_at = models.DateTimeField('处理时间', blank=True, null=True)
    reject_reason = models.TextField('驳回原因', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '成绩修改申请'
        verbose_name_plural = '成绩修改申请'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.grade_record.student.get_full_name()} - 成绩修改申请 ({self.get_status_display()})'
