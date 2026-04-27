from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from django.db import transaction
from .models import (
    Enrollment, EnrollmentCart, DropRequest, CourseSelectionWindow, EnrollmentStatus
)
from .serializers import (
    EnrollmentSerializer, EnrollmentListSerializer,
    EnrollmentCartSerializer, EnrollmentCartCreateSerializer,
    DropRequestSerializer, CourseSelectionWindowSerializer,
    EnrollmentCheckSerializer, BatchEnrollmentSerializer
)
from curriculum.models import CourseOffering, Semester
from core.permissions import IsAdmin, IsAdminOrStaff, IsAdminOrTeacher, IsStudent
from notifications.models import Notification, NotificationType, NotificationPriority
from notifications.tasks import process_notification


class EnrollmentViewSet(viewsets.ModelViewSet):
    queryset = Enrollment.objects.select_related(
        'student', 'course_offering', 'course_offering__course',
        'course_offering__teacher', 'student_class'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['student', 'course_offering', 'status', 'is_archived']
    search_fields = ['student__username', 'student__last_name', 'student__first_name',
                     'course_offering__course__name', 'course_offering__course__code']
    ordering_fields = ['enrolled_at', 'updated_at', 'grade']

    def get_serializer_class(self):
        if self.action == 'list':
            return EnrollmentListSerializer
        return EnrollmentSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_student:
            queryset = queryset.filter(student=user)
        elif user.is_teacher:
            queryset = queryset.filter(course_offering__teacher=user)
        elif not (user.is_admin or user.is_staff_user):
            queryset = queryset.none()
        
        return queryset

    def perform_create(self, serializer):
        raise NotImplementedError('使用 enroll 操作进行选课')

    @action(detail=False, methods=['post'], permission_classes=[IsStudent])
    def enroll(self, request):
        serializer = EnrollmentCheckSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        course_offering_id = serializer.validated_data['course_offering_id']
        
        try:
            course_offering = CourseOffering.objects.select_related(
                'course', 'semester', 'teacher'
            ).get(pk=course_offering_id)
        except CourseOffering.DoesNotExist:
            return Response(
                {'error': '课程不存在'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        semester = course_offering.semester
        is_allowed, message = CourseSelectionWindow.check_enrollment_allowed(semester)
        if not is_allowed:
            return Response(
                {'error': message or '选课不在有效时间内'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if Enrollment.objects.filter(
            student=request.user,
            course_offering=course_offering
        ).exists():
            return Response(
                {'error': '您已选择此课程'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if course_offering.is_full:
            return Response(
                {'error': '课程已满'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        temp_enrollment = Enrollment(
            student=request.user,
            course_offering=course_offering,
            status=EnrollmentStatus.ENROLLED
        )
        
        time_conflicts, conflict_courses = temp_enrollment.check_time_conflict()
        if time_conflicts:
            return Response(
                {
                    'error': '课程时间冲突',
                    'conflicts': time_conflicts,
                    'conflict_courses': [str(c) for c in conflict_courses]
                },
                status=status.HTTP_400_BAD_REQUEST
            )
        
        prereq_passed, failed_prereqs = temp_enrollment.check_prerequisites()
        if not prereq_passed:
            return Response(
                {'error': '未满足先修课程要求', 'failed_prereqs': failed_prereqs},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        with transaction.atomic():
            enrollment = Enrollment.objects.create(
                student=request.user,
                course_offering=course_offering,
                student_class=request.user.student_class if hasattr(request.user, 'student_class') else None,
                status=EnrollmentStatus.ENROLLED
            )
            
            course_offering.current_students += 1
            course_offering.save(update_fields=['current_students'])
            
            EnrollmentCart.objects.filter(
                student=request.user,
                course_offering=course_offering
            ).delete()
        
        return Response({
            'message': '选课成功',
            'enrollment': EnrollmentSerializer(enrollment).data
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], permission_classes=[IsStudent])
    def drop(self, request, pk=None):
        enrollment = self.get_object()
        
        if enrollment.student != request.user:
            return Response(
                {'error': '只能退选自己的课程'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        if enrollment.status != EnrollmentStatus.ENROLLED:
            return Response(
                {'error': '只能退选已选状态的课程'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        semester = enrollment.course_offering.semester
        is_allowed, message = CourseSelectionWindow.check_enrollment_allowed(semester)
        if not is_allowed:
            DropRequest.objects.create(
                enrollment=enrollment,
                student=request.user,
                reason=request.data.get('reason', '选课时间已过，需要审批退课')
            )
            return Response({
                'message': '选课时间已过，已提交退课申请，等待审批'
            }, status=status.HTTP_202_ACCEPTED)
        
        with transaction.atomic():
            enrollment.status = EnrollmentStatus.DROPPED
            enrollment.save(update_fields=['status', 'updated_at'])
            
            course_offering = enrollment.course_offering
            course_offering.current_students -= 1
            course_offering.save(update_fields=['current_students'])
        
        return Response({'message': '退课成功'})

    @action(detail=False, methods=['get'], permission_classes=[IsStudent])
    def my_enrollments(self, request):
        enrollments = self.get_queryset().filter(
            student=request.user,
            status=EnrollmentStatus.ENROLLED
        )
        serializer = self.get_serializer(enrollments, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrTeacher])
    def by_course(self, request):
        course_offering_id = request.query_params.get('course_offering')
        if not course_offering_id:
            return Response(
                {'error': '请提供课程ID'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        enrollments = self.get_queryset().filter(
            course_offering_id=course_offering_id,
            status=EnrollmentStatus.ENROLLED
        )
        serializer = self.get_serializer(enrollments, many=True)
        return Response(serializer.data)


class EnrollmentCartViewSet(viewsets.ModelViewSet):
    queryset = EnrollmentCart.objects.select_related(
        'student', 'course_offering', 'course_offering__course',
        'course_offering__teacher'
    ).all()
    permission_classes = [permissions.IsAuthenticated, IsStudent]
    serializer_class = EnrollmentCartSerializer

    def get_queryset(self):
        return super().get_queryset().filter(student=self.request.user)

    def perform_create(self, serializer):
        course_offering = serializer.validated_data['course_offering']
        
        is_allowed, message = CourseSelectionWindow.check_enrollment_allowed(course_offering.semester)
        if not is_allowed:
            from rest_framework.exceptions import ValidationError
            raise ValidationError(message or '选课不在有效时间内')
        
        serializer.save(student=self.request.user)

    @action(detail=False, methods=['post'])
    def add(self, request):
        serializer = EnrollmentCartCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        course_offering_id = serializer.validated_data['course_offering_id']
        
        try:
            course_offering = CourseOffering.objects.get(pk=course_offering_id)
        except CourseOffering.DoesNotExist:
            return Response(
                {'error': '课程不存在'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if Enrollment.objects.filter(
            student=request.user,
            course_offering=course_offering,
            status=EnrollmentStatus.ENROLLED
        ).exists():
            return Response(
                {'error': '您已选择此课程'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if EnrollmentCart.objects.filter(
            student=request.user,
            course_offering=course_offering
        ).exists():
            return Response(
                {'error': '此课程已在购物车中'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        is_allowed, message = CourseSelectionWindow.check_enrollment_allowed(course_offering.semester)
        if not is_allowed:
            return Response(
                {'error': message or '选课不在有效时间内'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        cart_item = EnrollmentCart.objects.create(
            student=request.user,
            course_offering=course_offering
        )
        
        return Response(
            EnrollmentCartSerializer(cart_item).data,
            status=status.HTTP_201_CREATED
        )

    @action(detail=False, methods=['post'])
    def batch_enroll(self, request):
        serializer = BatchEnrollmentSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        course_offering_ids = serializer.validated_data['course_offering_ids']
        results = []
        errors = []
        
        with transaction.atomic():
            for course_offering_id in course_offering_ids:
                try:
                    course_offering = CourseOffering.objects.select_related(
                        'course', 'semester', 'teacher'
                    ).get(pk=course_offering_id)
                except CourseOffering.DoesNotExist:
                    errors.append({'course_offering_id': course_offering_id, 'error': '课程不存在'})
                    continue
                
                if Enrollment.objects.filter(
                    student=request.user,
                    course_offering=course_offering,
                    status=EnrollmentStatus.ENROLLED
                ).exists():
                    errors.append({'course_offering_id': course_offering_id, 'error': '您已选择此课程'})
                    continue
                
                if course_offering.is_full:
                    errors.append({'course_offering_id': course_offering_id, 'error': '课程已满'})
                    continue
                
                temp_enrollment = Enrollment(
                    student=request.user,
                    course_offering=course_offering,
                    status=EnrollmentStatus.ENROLLED
                )
                
                time_conflicts, _ = temp_enrollment.check_time_conflict()
                if time_conflicts:
                    errors.append({
                        'course_offering_id': course_offering_id,
                        'error': '课程时间冲突',
                        'conflicts': time_conflicts
                    })
                    continue
                
                enrollment = Enrollment.objects.create(
                    student=request.user,
                    course_offering=course_offering,
                    student_class=request.user.student_class if hasattr(request.user, 'student_class') else None,
                    status=EnrollmentStatus.ENROLLED
                )
                
                course_offering.current_students += 1
                course_offering.save(update_fields=['current_students'])
                
                results.append(EnrollmentSerializer(enrollment).data)
            
            EnrollmentCart.objects.filter(
                student=request.user,
                course_offering_id__in=course_offering_ids
            ).delete()
        
        return Response({
            'successful': results,
            'failed': errors,
            'total_success': len(results),
            'total_failed': len(errors)
        })


class DropRequestViewSet(viewsets.ModelViewSet):
    queryset = DropRequest.objects.select_related(
        'enrollment', 'enrollment__course_offering', 'enrollment__course_offering__course',
        'student', 'processed_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = DropRequestSerializer
    filterset_fields = ['status']
    ordering_fields = ['-created_at']

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_student:
            queryset = queryset.filter(student=user)
        elif user.is_teacher:
            queryset = queryset.filter(
                enrollment__course_offering__teacher=user
            )
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(student=self.request.user, status='pending')

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrStaff])
    def pending(self, request):
        requests = self.get_queryset().filter(status='pending')
        serializer = self.get_serializer(requests, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def approve(self, request, pk=None):
        drop_request = self.get_object()
        
        if drop_request.status != 'pending':
            return Response(
                {'error': '只有待审批状态的申请可以处理'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        with transaction.atomic():
            enrollment = drop_request.enrollment
            enrollment.status = EnrollmentStatus.DROPPED
            enrollment.save(update_fields=['status', 'updated_at'])
            
            course_offering = enrollment.course_offering
            course_offering.current_students -= 1
            course_offering.save(update_fields=['current_students'])
            
            drop_request.status = 'approved'
            drop_request.processed_by = request.user
            drop_request.processed_at = timezone.now()
            drop_request.save()
        
        notification = Notification.objects.create(
            title="退课申请已批准",
            content=f"您的退课申请 \"{enrollment.course_offering.course.name}\" 已批准。",
            notification_type=NotificationType.ENROLLMENT,
            receiver=drop_request.student,
            related_model='DropRequest',
            related_object_id=drop_request.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '退课申请已批准'})

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def reject(self, request, pk=None):
        drop_request = self.get_object()
        
        if drop_request.status != 'pending':
            return Response(
                {'error': '只有待审批状态的申请可以处理'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reject_reason = request.data.get('reject_reason', '')
        if not reject_reason:
            return Response(
                {'error': '请提供驳回原因'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        drop_request.status = 'rejected'
        drop_request.processed_by = request.user
        drop_request.processed_at = timezone.now()
        drop_request.reject_reason = reject_reason
        drop_request.save()
        
        notification = Notification.objects.create(
            title="退课申请被驳回",
            content=f"您的退课申请 \"{drop_request.enrollment.course_offering.course.name}\" 被驳回。驳回原因：{reject_reason}",
            notification_type=NotificationType.ENROLLMENT,
            priority=NotificationPriority.HIGH,
            receiver=drop_request.student,
            related_model='DropRequest',
            related_object_id=drop_request.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '退课申请已驳回'})


class CourseSelectionWindowViewSet(viewsets.ModelViewSet):
    queryset = CourseSelectionWindow.objects.select_related('semester').all()
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CourseSelectionWindowSerializer
    filterset_fields = ['semester', 'is_active']
    ordering_fields = ['-start_time']

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAdminOrStaff()]
        return [permissions.IsAuthenticated()]

    @action(detail=False, methods=['get'])
    def current(self, request):
        semester_id = request.query_params.get('semester')
        if semester_id:
            try:
                semester = Semester.objects.get(pk=semester_id)
                window = CourseSelectionWindow.get_current_window(semester)
            except Semester.DoesNotExist:
                return Response(
                    {'error': '学期不存在'},
                    status=status.HTTP_404_NOT_FOUND
                )
        else:
            window = CourseSelectionWindow.get_current_window()
        
        if window:
            return Response({
                'has_active_window': True,
                'window': CourseSelectionWindowSerializer(window).data,
                'is_open': window.is_open,
                'status': window.status
            })
        
        return Response({
            'has_active_window': False,
            'message': '当前没有开放的选课窗口'
        })

    @action(detail=False, methods=['get'])
    def check_status(self, request):
        semester_id = request.query_params.get('semester')
        
        if semester_id:
            try:
                semester = Semester.objects.get(pk=semester_id)
                is_allowed, message = CourseSelectionWindow.check_enrollment_allowed(semester)
                enrollment_status = semester.get_enrollment_status()
            except Semester.DoesNotExist:
                return Response(
                    {'error': '学期不存在'},
                    status=status.HTTP_404_NOT_FOUND
                )
        else:
            is_allowed, message = CourseSelectionWindow.check_enrollment_allowed()
            enrollment_status = 'unknown'
        
        return Response({
            'can_enroll': is_allowed,
            'message': message,
            'enrollment_status': enrollment_status,
            'current_time': timezone.now()
        })

    @action(detail=True, methods=['get'])
    def status_info(self, request, pk=None):
        window = self.get_object()
        
        return Response({
            'id': window.id,
            'name': window.name,
            'semester': str(window.semester),
            'start_time': window.start_time,
            'end_time': window.end_time,
            'is_active': window.is_active,
            'is_open': window.is_open,
            'status': window.status,
            'current_time': timezone.now()
        })
