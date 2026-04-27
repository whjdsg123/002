from django.db import models
from django.utils.translation import gettext_lazy as _
from accounts.models import User, Department


class AchievementType(models.TextChoices):
    TEXTBOOK = 'textbook', _('教材')
    TEACHING_PAPER = 'teaching_paper', _('教改论文')
    TEACHING_AWARD = 'teaching_award', _('教学成果奖')
    COURSE_AWARD = 'course_award', _('课程获奖')
    OTHER = 'other', _('其他')


class AchievementStatus(models.TextChoices):
    DRAFT = 'draft', _('草稿')
    SUBMITTED = 'submitted', _('已提交')
    CHECKING = 'checking', _('查重中')
    PENDING_REVIEW = 'pending_review', _('待审核')
    APPROVED = 'approved', _('已通过')
    REJECTED = 'rejected', _('已驳回')
    DUPLICATE = 'duplicate', _('重复')


class TeachingAchievement(models.Model):
    title = models.CharField('成果名称', max_length=200)
    achievement_type = models.CharField(
        '成果类型',
        max_length=20,
        choices=AchievementType.choices,
        default=AchievementType.TEACHING_PAPER
    )
    submitter = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='提交人',
        related_name='achievements'
    )
    co_authors = models.ManyToManyField(
        User,
        verbose_name='合作者',
        related_name='co_authored_achievements',
        blank=True
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        verbose_name='所属院系',
        blank=True,
        null=True,
        related_name='achievements'
    )
    description = models.TextField('成果描述', blank=True, null=True)
    
    publisher = models.CharField('出版社/期刊名称', max_length=200, blank=True, null=True)
    publication_date = models.DateField('出版/发表日期', blank=True, null=True)
    isbn = models.CharField('ISBN/刊号', max_length=50, blank=True, null=True)
    page_count = models.IntegerField('页数', blank=True, null=True)
    
    award_level = models.CharField('获奖等级', max_length=100, blank=True, null=True)
    award_organization = models.CharField('颁奖单位', max_length=200, blank=True, null=True)
    award_date = models.DateField('获奖日期', blank=True, null=True)
    
    document = models.FileField('成果文件', upload_to='achievements/documents/', blank=True, null=True)
    supporting_materials = models.FileField('证明材料', upload_to='achievements/supporting/', blank=True, null=True)
    abstract_text = models.TextField('摘要', blank=True, null=True)
    keywords = models.CharField('关键词', max_length=500, blank=True, null=True)
    
    status = models.CharField(
        '状态',
        max_length=20,
        choices=AchievementStatus.choices,
        default=AchievementStatus.DRAFT
    )
    submitted_at = models.DateTimeField('提交时间', blank=True, null=True)
    checked_at = models.DateTimeField('查重时间', blank=True, null=True)
    processed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='审核人',
        blank=True,
        null=True,
        related_name='processed_achievements'
    )
    processed_at = models.DateTimeField('审核时间', blank=True, null=True)
    reject_reason = models.TextField('驳回原因', blank=True, null=True)
    notes = models.TextField('备注', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '教学成果'
        verbose_name_plural = '教学成果'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.get_achievement_type_display()})'

    def get_keywords_list(self):
        if self.keywords:
            return [k.strip() for k in self.keywords.split(',')]
        return []


class PlagiarismCheck(models.Model):
    RESULT_STATUS = [
        ('pending', '待处理'),
        ('running', '检查中'),
        ('completed', '已完成'),
        ('failed', '检查失败'),
    ]

    achievement = models.ForeignKey(
        TeachingAchievement,
        on_delete=models.CASCADE,
        verbose_name='成果',
        related_name='plagiarism_checks'
    )
    check_id = models.CharField('检查ID', max_length=100, unique=True)
    status = models.CharField(
        '状态',
        max_length=20,
        choices=RESULT_STATUS,
        default='pending'
    )
    similarity_score = models.DecimalField(
        '相似度',
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True
    )
    result_details = models.JSONField('检查结果详情', blank=True, null=True)
    similar_achievements = models.ManyToManyField(
        'self',
        verbose_name='相似成果',
        symmetrical=False,
        blank=True
    )
    report_file = models.FileField('查重报告', upload_to='plagiarism_reports/', blank=True, null=True)
    is_duplicate = models.BooleanField('是否重复', default=False)
    threshold = models.DecimalField('重复阈值', max_digits=5, decimal_places=2, default=0.30)
    
    started_at = models.DateTimeField('开始时间', blank=True, null=True)
    completed_at = models.DateTimeField('完成时间', blank=True, null=True)
    error_message = models.TextField('错误信息', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '查重记录'
        verbose_name_plural = '查重记录'
        ordering = ['-created_at']

    def __str__(self):
        return f'查重记录: {self.achievement.title} - {self.get_status_display()}'

    @property
    def is_similar(self):
        if self.similarity_score is None:
            return False
        return self.similarity_score >= self.threshold


class AchievementReview(models.Model):
    achievement = models.ForeignKey(
        TeachingAchievement,
        on_delete=models.CASCADE,
        verbose_name='成果',
        related_name='reviews'
    )
    reviewer = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='审核人',
        related_name='achievement_reviews'
    )
    review_comment = models.TextField('审核意见')
    is_approved = models.BooleanField('是否通过')
    review_date = models.DateTimeField('审核时间', auto_now_add=True)
    
    class Meta:
        verbose_name = '成果审核记录'
        verbose_name_plural = '成果审核记录'
        ordering = ['-review_date']

    def __str__(self):
        return f'{self.reviewer.get_full_name()} 审核 {self.achievement.title}'


class AchievementArchive(models.Model):
    achievement = models.OneToOneField(
        TeachingAchievement,
        on_delete=models.CASCADE,
        verbose_name='成果',
        related_name='archive'
    )
    archive_number = models.CharField('归档编号', max_length=50, unique=True)
    archive_date = models.DateField('归档日期')
    archived_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        verbose_name='归档人',
        blank=True,
        null=True
    )
    location = models.CharField('存放位置', max_length=200, blank=True, null=True)
    notes = models.TextField('备注', blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = '成果归档'
        verbose_name_plural = '成果归档'
        ordering = ['-archive_date']

    def __str__(self):
        return f'{self.archive_number} - {self.achievement.title}'
