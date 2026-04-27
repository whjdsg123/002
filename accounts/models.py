from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _


class UserRole(models.TextChoices):
    ADMIN = 'admin', _('系统管理员')
    TEACHER = 'teacher', _('教师')
    STUDENT = 'student', _('学生')
    STAFF = 'staff', _('教务人员')
    LAB_MANAGER = 'lab_manager', _('实验室管理员')


class Department(models.Model):
    name = models.CharField('院系名称', max_length=100)
    code = models.CharField('院系代码', max_length=20, unique=True)
    description = models.TextField('院系描述', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '院系'
        verbose_name_plural = '院系'
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name}'


class User(AbstractUser):
    role = models.CharField(
        '用户角色',
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.STUDENT
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        verbose_name='所属院系',
        blank=True,
        null=True,
        related_name='users'
    )
    phone = models.CharField('联系电话', max_length=20, blank=True, null=True)
    id_number = models.CharField('身份证号', max_length=18, blank=True, null=True)
    student_id = models.CharField('学号', max_length=20, blank=True, null=True, unique=True)
    teacher_id = models.CharField('工号', max_length=20, blank=True, null=True, unique=True)
    gender = models.CharField(
        '性别',
        max_length=10,
        choices=[('male', '男'), ('female', '女')],
        blank=True,
        null=True
    )
    birth_date = models.DateField('出生日期', blank=True, null=True)
    address = models.TextField('住址', blank=True, null=True)
    avatar = models.ImageField('头像', upload_to='avatars/', blank=True, null=True)

    class Meta:
        verbose_name = '用户'
        verbose_name_plural = '用户'
        ordering = ['username']

    def __str__(self):
        return f'{self.get_role_display()} - {self.username} ({self.get_full_name()})'

    @property
    def is_admin(self):
        return self.role == UserRole.ADMIN

    @property
    def is_teacher(self):
        return self.role == UserRole.TEACHER

    @property
    def is_student(self):
        return self.role == UserRole.STUDENT

    @property
    def is_staff_user(self):
        return self.role == UserRole.STAFF

    @property
    def is_lab_manager(self):
        return self.role == UserRole.LAB_MANAGER


class Major(models.Model):
    name = models.CharField('专业名称', max_length=100)
    code = models.CharField('专业代码', max_length=20, unique=True)
    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        verbose_name='所属院系',
        related_name='majors'
    )
    description = models.TextField('专业描述', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '专业'
        verbose_name_plural = '专业'
        ordering = ['code']

    def __str__(self):
        return f'{self.code} - {self.name} ({self.department.name})'


class Class(models.Model):
    name = models.CharField('班级名称', max_length=50)
    code = models.CharField('班级代码', max_length=20, unique=True)
    major = models.ForeignKey(
        Major,
        on_delete=models.CASCADE,
        verbose_name='所属专业',
        related_name='classes'
    )
    grade = models.IntegerField('年级')
    student_count = models.IntegerField('学生人数', default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '班级'
        verbose_name_plural = '班级'
        ordering = ['-grade', 'code']

    def __str__(self):
        return f'{self.name} ({self.grade}级)'
