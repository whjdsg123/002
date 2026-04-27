from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from .models import (
    TeachingAchievement, PlagiarismCheck, AchievementReview, AchievementArchive,
    AchievementType, AchievementStatus
)
from .serializers import (
    TeachingAchievementSerializer, TeachingAchievementListSerializer,
    PlagiarismCheckSerializer, AchievementReviewSerializer,
    AchievementArchiveSerializer, AchievementSubmitSerializer,
    BatchPlagiarismCheckSerializer
)
from .tasks import run_plagiarism_check, batch_plagiarism_check
from core.utils import SimplePlagiarismChecker, generate_unique_code
from core.permissions import IsAdmin, IsAdminOrStaff, IsAdminOrTeacher
from notifications.models import Notification, NotificationType, NotificationPriority
from notifications.tasks import process_notification
import logging

logger = logging.getLogger(__name__)


class TeachingAchievementViewSet(viewsets.ModelViewSet):
    queryset = TeachingAchievement.objects.select_related(
        'submitter', 'department', 'processed_by'
    ).prefetch_related('co_authors').all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['achievement_type', 'status', 'department']
    search_fields = ['title', 'description', 'publisher', 'keywords']
    ordering_fields = ['created_at', 'publication_date', 'award_date']

    def get_serializer_class(self):
        if self.action == 'list':
            return TeachingAchievementListSerializer
        return TeachingAchievementSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if not (user.is_admin or user.is_staff_user):
            if user.is_teacher:
                queryset = queryset.filter(
                    submitter=user
                ) | queryset.filter(
                    co_authors=user
                )
                queryset = queryset.distinct()
            else:
                queryset = queryset.filter(submitter=user)
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(
            submitter=self.request.user,
            department=self.request.user.department,
            status=AchievementStatus.DRAFT
        )

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        achievement = self.get_object()
        
        if achievement.submitter != request.user and not (request.user.is_admin or request.user.is_staff_user):
            return Response(
                {'error': '只能提交自己的成果'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if achievement.status != AchievementStatus.DRAFT:
            return Response(
                {'error': '只有草稿状态的成果可以提交'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not achievement.title:
            return Response(
                {'error': '请填写成果名称'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        achievement.status = AchievementStatus.SUBMITTED
        achievement.submitted_at = timezone.now()
        achievement.save(update_fields=['status', 'submitted_at'])
        
        check = PlagiarismCheck.objects.create(
            achievement=achievement,
            check_id=generate_unique_code('PC', 6),
            threshold=0.30
        )
        
        run_plagiarism_check.delay(check.id)
        
        return Response({
            'message': '成果已提交，正在进行查重',
            'check_id': check.id
        })

    @action(detail=True, methods=['post'])
    def resubmit(self, request, pk=None):
        achievement = self.get_object()
        
        if achievement.submitter != request.user and not (request.user.is_admin or request.user.is_staff_user):
            return Response(
                {'error': '只能重新提交自己的成果'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if achievement.status not in [AchievementStatus.REJECTED, AchievementStatus.DUPLICATE]:
            return Response(
                {'error': '只有被驳回或重复状态的成果可以重新提交'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        achievement.status = AchievementStatus.SUBMITTED
        achievement.submitted_at = timezone.now()
        achievement.save(update_fields=['status', 'submitted_at'])
        
        check = PlagiarismCheck.objects.create(
            achievement=achievement,
            check_id=generate_unique_code('PC', 6),
            threshold=0.30
        )
        
        run_plagiarism_check.delay(check.id)
        
        return Response({
            'message': '成果已重新提交，正在进行查重',
            'check_id': check.id
        })

    @action(detail=False, methods=['post'], permission_classes=[IsAdminOrStaff])
    def batch_submit(self, request):
        serializer = BatchPlagiarismCheckSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        achievement_ids = serializer.validated_data['achievement_ids']
        results = batch_plagiarism_check.delay(achievement_ids)
        
        return Response({
            'message': '批量查重任务已提交',
            'task_id': results.id
        })

    @action(detail=False, methods=['get'])
    def my_achievements(self, request):
        achievements = TeachingAchievement.objects.filter(
            submitter=request.user
        ).select_related('department', 'processed_by')
        
        page = self.paginate_queryset(achievements)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(achievements, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrStaff])
    def pending_review(self, request):
        achievements = TeachingAchievement.objects.filter(
            status=AchievementStatus.PENDING_REVIEW
        ).select_related('submitter', 'department')
        
        page = self.paginate_queryset(achievements)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(achievements, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrStaff])
    def duplicates(self, request):
        achievements = TeachingAchievement.objects.filter(
            status=AchievementStatus.DUPLICATE
        ).select_related('submitter', 'department')
        
        page = self.paginate_queryset(achievements)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(achievements, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def approve(self, request, pk=None):
        achievement = self.get_object()
        
        if achievement.status != AchievementStatus.PENDING_REVIEW:
            return Response(
                {'error': '只有待审核状态的成果可以通过'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        review_comment = request.data.get('review_comment', '')
        
        achievement.status = AchievementStatus.APPROVED
        achievement.processed_by = request.user
        achievement.processed_at = timezone.now()
        achievement.save(update_fields=['status', 'processed_by', 'processed_at'])
        
        AchievementReview.objects.create(
            achievement=achievement,
            reviewer=request.user,
            review_comment=review_comment or '审核通过',
            is_approved=True
        )
        
        notification = Notification.objects.create(
            title=f"教学成果审核通过",
            content=f"您提交的教学成果 \"{achievement.title}\" 已审核通过。",
            notification_type=NotificationType.ACHIEVEMENT,
            receiver=achievement.submitter,
            related_model='TeachingAchievement',
            related_object_id=achievement.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '成果已通过审核'})

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def reject(self, request, pk=None):
        achievement = self.get_object()
        
        if achievement.status != AchievementStatus.PENDING_REVIEW:
            return Response(
                {'error': '只有待审核状态的成果可以驳回'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reject_reason = request.data.get('reject_reason', '')
        if not reject_reason:
            return Response(
                {'error': '请提供驳回原因'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        achievement.status = AchievementStatus.REJECTED
        achievement.processed_by = request.user
        achievement.processed_at = timezone.now()
        achievement.reject_reason = reject_reason
        achievement.save(update_fields=['status', 'processed_by', 'processed_at', 'reject_reason'])
        
        AchievementReview.objects.create(
            achievement=achievement,
            reviewer=request.user,
            review_comment=reject_reason,
            is_approved=False
        )
        
        notification = Notification.objects.create(
            title=f"教学成果审核驳回",
            content=f"您提交的教学成果 \"{achievement.title}\" 被驳回。驳回原因：{reject_reason}",
            notification_type=NotificationType.ACHIEVEMENT,
            priority=NotificationPriority.HIGH,
            receiver=achievement.submitter,
            related_model='TeachingAchievement',
            related_object_id=achievement.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '成果已驳回'})

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def archive(self, request, pk=None):
        achievement = self.get_object()
        
        if achievement.status != AchievementStatus.APPROVED:
            return Response(
                {'error': '只有已通过的成果可以归档'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if hasattr(achievement, 'archive'):
            return Response(
                {'error': '成果已归档'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        location = request.data.get('location', '')
        notes = request.data.get('notes', '')
        
        archive = AchievementArchive.objects.create(
            achievement=achievement,
            archive_number=generate_unique_code('ARC', 8),
            archive_date=timezone.now().date(),
            archived_by=request.user,
            location=location,
            notes=notes
        )
        
        return Response({
            'message': '成果已归档',
            'archive_number': archive.archive_number
        })

    @action(detail=True, methods=['get'])
    def check_history(self, request, pk=None):
        achievement = self.get_object()
        
        checks = PlagiarismCheck.objects.filter(
            achievement=achievement
        ).order_by('-created_at')
        
        serializer = PlagiarismCheckSerializer(checks, many=True)
        return Response(serializer.data)


class PlagiarismCheckViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PlagiarismCheck.objects.select_related(
        'achievement'
    ).all()
    serializer_class = PlagiarismCheckSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['status', 'is_duplicate']
    search_fields = ['check_id', 'achievement__title']
    ordering_fields = ['created_at', 'similarity_score']

    @action(detail=True, methods=['post'])
    def rerun(self, request, pk=None):
        check = self.get_object()
        
        if check.status == 'running':
            return Response(
                {'error': '查重任务正在进行中'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        new_check = PlagiarismCheck.objects.create(
            achievement=check.achievement,
            check_id=generate_unique_code('PC', 6),
            threshold=check.threshold
        )
        
        run_plagiarism_check.delay(new_check.id)
        
        return Response({
            'message': '查重任务已重新提交',
            'new_check_id': new_check.id
        })


class AchievementReviewViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AchievementReview.objects.select_related(
        'achievement', 'reviewer'
    ).all()
    serializer_class = AchievementReviewSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['is_approved']
    search_fields = ['achievement__title', 'review_comment']
    ordering_fields = ['review_date']


class AchievementArchiveViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AchievementArchive.objects.select_related(
        'achievement', 'archived_by'
    ).all()
    serializer_class = AchievementArchiveSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['location']
    search_fields = ['archive_number', 'achievement__title']
    ordering_fields = ['archive_date']

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        archive = self.get_object()
        
        return Response({
            'archive_number': archive.archive_number,
            'achievement_title': archive.achievement.title,
            'archive_date': archive.archive_date,
            'location': archive.location,
            'notes': archive.notes
        })
