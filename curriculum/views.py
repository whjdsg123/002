from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from django.utils import timezone
from .models import Course, Semester, TeachingPlan, CourseOffering, TeachingDocument, CourseStatus
from .serializers import (
    CourseSerializer, SemesterSerializer, TeachingPlanSerializer,
    CourseOfferingSerializer, CourseOfferingListSerializer,
    TeachingDocumentSerializer
)
from core.permissions import IsAdmin, IsAdminOrStaff, IsAdminOrTeacher


class CourseViewSet(viewsets.ModelViewSet):
    queryset = Course.objects.select_related('department', 'created_by').all()
    serializer_class = CourseSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['department', 'course_type', 'status']
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['name', 'code', 'credits', 'created_at']

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def submit_for_review(self, request, pk=None):
        course = self.get_object()
        if course.status != CourseStatus.DRAFT:
            return Response(
                {'error': '只有草稿状态的课程才能提交审核'},
                status=status.HTTP_400_BAD_REQUEST
            )
        course.status = CourseStatus.PENDING
        course.save()
        return Response({'message': '课程已提交审核', 'status': course.status})

    @action(detail=True, methods=['post'], permission_classes=[IsAdmin])
    def approve(self, request, pk=None):
        course = self.get_object()
        if course.status != CourseStatus.PENDING:
            return Response(
                {'error': '只有待审核状态的课程才能通过'},
                status=status.HTTP_400_BAD_REQUEST
            )
        course.status = CourseStatus.APPROVED
        course.save()
        return Response({'message': '课程已通过审核', 'status': course.status})

    @action(detail=True, methods=['post'], permission_classes=[IsAdmin])
    def reject(self, request, pk=None):
        course = self.get_object()
        if course.status != CourseStatus.PENDING:
            return Response(
                {'error': '只有待审核状态的课程才能驳回'},
                status=status.HTTP_400_BAD_REQUEST
            )
        course.status = CourseStatus.REJECTED
        course.save()
        return Response({'message': '课程已驳回', 'status': course.status})


class SemesterViewSet(viewsets.ModelViewSet):
    queryset = Semester.objects.all()
    serializer_class = SemesterSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['academic_year', 'is_active']
    search_fields = ['name', 'academic_year']
    ordering_fields = ['start_date', 'end_date', 'academic_year']

    @action(detail=False, methods=['get'])
    def current(self, request):
        semester = Semester.objects.filter(is_active=True).first()
        if semester:
            serializer = self.get_serializer(semester)
            return Response(serializer.data)
        return Response(
            {'error': '当前没有激活的学期'},
            status=status.HTTP_404_NOT_FOUND
        )

    @action(detail=True, methods=['post'])
    def activate(self, request, pk=None):
        semester = self.get_object()
        semester.is_active = True
        semester.save()
        return Response({'message': '学期已激活'})


class TeachingPlanViewSet(viewsets.ModelViewSet):
    queryset = TeachingPlan.objects.select_related(
        'major', 'course', 'semester'
    ).all()
    serializer_class = TeachingPlanSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    filterset_fields = ['major', 'course', 'semester', 'recommended_grade']
    search_fields = ['course__name', 'course__code']
    ordering_fields = ['recommended_grade', 'created_at']


class CourseOfferingViewSet(viewsets.ModelViewSet):
    queryset = CourseOffering.objects.select_related(
        'course', 'semester', 'teacher'
    ).prefetch_related('classes').all()
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]
    filterset_fields = ['course', 'semester', 'teacher', 'is_locked']
    search_fields = ['course__name', 'course__code', 'section_number']
    ordering_fields = ['section_number', 'current_students', 'created_at']

    def get_serializer_class(self):
        if self.action in ['list']:
            return CourseOfferingListSerializer
        return CourseOfferingSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_teacher and not (user.is_admin or user.is_staff_user):
            queryset = queryset.filter(teacher=user)
        
        return queryset

    @action(detail=False, methods=['get'])
    def my_taught(self, request):
        if not request.user.is_teacher:
            return Response(
                {'error': '只有教师可以查看自己的授课'},
                status=status.HTTP_403_FORBIDDEN
            )
        offerings = CourseOffering.objects.filter(
            teacher=request.user
        ).select_related('course', 'semester')
        serializer = CourseOfferingListSerializer(offerings, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def lock(self, request, pk=None):
        offering = self.get_object()
        if offering.is_locked:
            return Response(
                {'error': '课程已经锁定'},
                status=status.HTTP_400_BAD_REQUEST
            )
        offering.is_locked = True
        offering.save()
        return Response({'message': '课程已锁定'})

    @action(detail=True, methods=['post'])
    def unlock(self, request, pk=None):
        offering = self.get_object()
        if not offering.is_locked:
            return Response(
                {'error': '课程未锁定'},
                status=status.HTTP_400_BAD_REQUEST
            )
        offering.is_locked = False
        offering.save()
        return Response({'message': '课程已解锁'})


class TeachingDocumentViewSet(viewsets.ModelViewSet):
    queryset = TeachingDocument.objects.select_related(
        'course_offering', 'uploaded_by'
    ).all()
    serializer_class = TeachingDocumentSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['course_offering', 'document_type', 'is_archived']
    search_fields = ['title', 'description']
    ordering_fields = ['created_at']

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_student:
            queryset = queryset.filter(is_archived=False)
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(uploaded_by=self.request.user)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def archive(self, request, pk=None):
        document = self.get_object()
        if document.is_archived:
            return Response(
                {'error': '文档已归档'},
                status=status.HTTP_400_BAD_REQUEST
            )
        document.is_archived = True
        document.save()
        return Response({'message': '文档已归档'})
