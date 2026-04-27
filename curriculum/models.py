from django.db import models
from django.utils.translation import gettext_lazy as _
from accounts.models import Department, User, Major, Class


class CourseType(models.TextChoices):
    COMPULSORY = 'compulsory', _('必修课')
    ELECTIVE = 'elective', _('选修课')
    OPTIONAL = 'optional', _('任选课')


class CourseStatus(models.TextChoices):
    DRAFT = 'draft', _('草稿')
    PENDING = 'pending', _('待审核')
    APPROVED = 'approved', _('已通过')
    REJECTED = 'rejected', _('已驳回')


class Course(models.Model):
    name = models.CharField('课程名称', max_length=100)
    code = models.CharField('课程代码', max_length=20, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        verbose_name='开课院系',
        related_name='courses'
    )
    course_type = models.CharField(
        '课程类型',
        max_length=20,
        choices=CourseType.choices,
        default=CourseType.COMPULSORY
    )
    credits = models.DecimalField('学分', max_digits=3, decimal_places=1)
    total_hours = models.IntegerField('总学时')
    theory_hours = models.IntegerField('理论学时', default=0)
    practice_hours = models.IntegerField('实践学时', default=0)
    experiment_hours = models.IntegerField('实验学时', default=0)
    description = models.TextField('课程描述', blank=True, null=True)
    syllabus = models.TextField('教学大纲', blank=True, null=True)
    prerequisites = models.ManyToManyField(
        'self',
        verbose_name='先修课程',
        symmetrical=False,
        blank=True,
        related_name='post_requisites'
    )
    status = models.CharField(
        '状态',
        max_length=20,
        choices=CourseStatus.choices,
        default=CourseStatus.DRAFT
    )
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='创建人',
        blank=True,
        null=True,
        related_name='created_courses'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '课程'
        verbose_name_plural = '课程'
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name} ({self.credits}学分)'


class Semester(models.Model):
    name = models.CharField('学期名称', max_length=50)
    academic_year = models.CharField('学年', max_length=20)
    semester_number = models.IntegerField('学期序号', choices=[(1, '第一学期'), (2, '第二学期')])
    start_date = models.DateField('开始日期')
    end_date = models.DateField('结束日期')
    enrollment_start = models.DateField('选课开始日期', blank=True, null=True)
    enrollment_end = models.DateField('选课截止日期', blank=True, null=True)
    grade_submit_deadline = models.DateField('成绩提交截止日期', blank=True, null=True)
    is_active = models.BooleanField('是否当前学期', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '学期'
        verbose_name_plural = '学期'
        ordering = ['-academic_year', '-semester_number']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self.is_active:
            Semester.objects.filter(is_active=True).exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)

    def is_enrollment_active(self):
        from django.utils import timezone
        now = timezone.now().date()
        if self.enrollment_start and self.enrollment_end:
            return self.enrollment_start <= now <= self.enrollment_end
        return False

    def is_grade_submit_active(self):
        from django.utils import timezone
        now = timezone.now().date()
        if self.grade_submit_deadline:
            return now <= self.grade_submit_deadline
        return False

    def check_grade_submit_allowed(self):
        from django.utils import timezone
        now = timezone.now().date()
        
        if not self.grade_submit_deadline:
            return True, None
        
        if now > self.grade_submit_deadline:
            return False, f'成绩提交已截止（截止日期：{self.grade_submit_deadline}）'
        
        return True, None

    def get_enrollment_status(self):
        from django.utils import timezone
        now = timezone.now().date()
        
        if not self.enrollment_start or not self.enrollment_end:
            return 'not_configured'
        
        if now < self.enrollment_start:
            return 'upcoming'
        elif now > self.enrollment_end:
            return 'closed'
        else:
            return 'active'

    def get_grade_submit_status(self):
        from django.utils import timezone
        now = timezone.now().date()
        
        if not self.grade_submit_deadline:
            return 'not_configured'
        
        if now > self.grade_submit_deadline:
            return 'closed'
        else:
            return 'active'


class TeachingPlan(models.Model):
    major = models.ForeignKey(
        Major,
        on_delete=models.CASCADE,
        verbose_name='专业',
        related_name='teaching_plans'
    )
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='teaching_plans'
    )
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        verbose_name='开课学期',
        related_name='teaching_plans'
    )
    recommended_grade = models.IntegerField('建议年级')
    week_hours = models.IntegerField('周学时', default=2)
    is_required = models.BooleanField('是否必修', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '教学计划'
        verbose_name_plural = '教学计划'
        unique_together = ['major', 'course', 'semester']
        ordering = ['semester', 'recommended_grade']

    def __str__(self):
        return f'{self.major.name} - {self.course.name} ({self.semester.name})'


class CourseOffering(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='offerings'
    )
    semester = models.ForeignKey(
        Semester,
        on_delete=models.CASCADE,
        verbose_name='学期',
        related_name='course_offerings'
    )
    teacher = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='授课教师',
        related_name='taught_courses'
    )
    classes = models.ManyToManyField(
        Class,
        verbose_name='授课班级',
        related_name='course_offerings',
        blank=True
    )
    section_number = models.CharField('课程序号', max_length=10)
    max_students = models.IntegerField('最大人数', default=60)
    current_students = models.IntegerField('当前人数', default=0)
    is_locked = models.BooleanField('是否锁定', default=False)
    notes = models.TextField('备注', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '课程开设'
        verbose_name_plural = '课程开设'
        unique_together = ['course', 'semester', 'section_number']
        ordering = ['semester', 'course__code']

    def __str__(self):
        return f'{self.course.code}-{self.section_number} {self.course.name} ({self.teacher.get_full_name()})'

    @property
    def available_slots(self):
        return self.max_students - self.current_students

    @property
    def is_full(self):
        return self.current_students >= self.max_students


class TeachingDocument(models.Model):
    DOCUMENT_TYPES = [
        ('syllabus', '教学大纲'),
        ('lesson_plan', '教案'),
        ('ppt', '课件PPT'),
        ('exam_paper', '试卷'),
        ('answer_key', '答案'),
        ('other', '其他'),
    ]

    course_offering = models.ForeignKey(
        CourseOffering,
        on_delete=models.CASCADE,
        verbose_name='课程',
        related_name='documents'
    )
    document_type = models.CharField('文档类型', max_length=20, choices=DOCUMENT_TYPES)
    title = models.CharField('文档标题', max_length=200)
    file = models.FileField('文件', upload_to='teaching_documents/')
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='上传人',
        null=True,
        blank=True
    )
    description = models.TextField('描述', blank=True, null=True)
    is_archived = models.BooleanField('是否归档', default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '教学文档'
        verbose_name_plural = '教学文档'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.get_document_type_display()})'
