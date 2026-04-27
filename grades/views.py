from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from django.db import transaction
from .models import (
    GradeRecord, GradeWeight, GradeArchive, GradeChangeRequest, GradeStatus, GradeType
)
from .serializers import (
    GradeRecordSerializer, GradeRecordListSerializer, GradeRecordInputSerializer,
    GradeWeightSerializer, GradeArchiveSerializer, GradeChangeRequestSerializer,
    GradeImportSerializer, GradeExportSerializer
)
from enrollment.models import Enrollment, EnrollmentStatus
from curriculum.models import CourseOffering, Semester
from core.permissions import IsAdmin, IsAdminOrStaff, IsAdminOrTeacher, IsStudent
from notifications.models import Notification, NotificationType, NotificationPriority
from notifications.tasks import process_notification


class GradeRecordViewSet(viewsets.ModelViewSet):
    queryset = GradeRecord.objects.select_related(
        'enrollment', 'course_offering', 'course_offering__course',
        'course_offering__teacher', 'student', 'submitted_by',
        'approved_by', 'archived_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['course_offering', 'student', 'grade_type', 'status', 'is_pass']
    search_fields = ['student__username', 'student__last_name', 'student__first_name',
                     'course_offering__course__name', 'course_offering__course__code']
    ordering_fields = ['-created_at', '-updated_at', 'total_score', 'student__last_name']

    def get_serializer_class(self):
        if self.action == 'list':
            return GradeRecordListSerializer
        if self.action in ['update', 'partial_update']:
            return GradeRecordInputSerializer
        return GradeRecordSerializer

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

    def check_grade_submit_allowed(self, course_offering):
        semester = course_offering.semester
        is_allowed, message = semester.check_grade_submit_allowed()
        return is_allowed, message

    @action(detail=False, methods=['post'], permission_classes=[IsAdminOrTeacher])
    def submit_grades(self, request):
        course_offering_id = request.data.get('course_offering_id')
        if not course_offering_id:
            return Response(
                {'error': '请提供课程开设ID'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            course_offering = CourseOffering.objects.select_related(
                'course', 'semester', 'teacher'
            ).get(pk=course_offering_id)
        except CourseOffering.DoesNotExist:
            return Response(
                {'error': '课程开设不存在'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        if request.user.is_teacher and course_offering.teacher != request.user:
            return Response(
                {'error': '您不是该课程的授课教师'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        is_allowed, message = self.check_grade_submit_allowed(course_offering)
        if not is_allowed:
            return Response(
                {'error': message or '成绩提交不在有效时间内'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        grades_data = request.data.get('grades', [])
        if not grades_data:
            return Response(
                {'error': '请提供成绩数据'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        results = []
        errors = []
        
        with transaction.atomic():
            for grade_data in grades_data:
                student_id = grade_data.get('student_id')
                enrollment_id = grade_data.get('enrollment_id')
                
                try:
                    if enrollment_id:
                        grade_record = GradeRecord.objects.select_related(
                            'enrollment', 'student', 'course_offering'
                        ).get(pk=enrollment_id, course_offering=course_offering)
                    elif student_id:
                        grade_record = GradeRecord.objects.select_related(
                            'enrollment', 'student', 'course_offering'
                        ).get(student_id=student_id, course_offering=course_offering)
                    else:
                        errors.append({'error': '请提供学生ID或成绩记录ID'})
                        continue
                    
                    if grade_record.status == GradeStatus.APPROVED:
                        errors.append({
                            'student_id': grade_record.student.id,
                            'error': '成绩已审核，无法修改'
                        })
                        continue
                    
                    for field in ['usual_score', 'midterm_score', 'final_score', 'practice_score', 'experiment_score']:
                        if field in grade_data and grade_data[field] is not None:
                            score = grade_data[field]
                            if score < 0 or score > 100:
                                errors.append({
                                    'student_id': grade_record.student.id,
                                    'error': f'{field} 必须在0-100之间'
                                })
                                continue
                            setattr(grade_record, field, score)
                    
                    if 'remarks' in grade_data:
                        grade_record.remarks = grade_data['remarks']
                    
                    grade_record.status = GradeStatus.SUBMITTED
                    grade_record.submitted_by = request.user
                    grade_record.submitted_at = timezone.now()
                    grade_record.save()
                    
                    results.append(GradeRecordSerializer(grade_record).data)
                    
                except GradeRecord.DoesNotExist:
                    errors.append({
                        'student_id': student_id,
                        'error': '成绩记录不存在'
                    })
                except Exception as e:
                    errors.append({
                        'student_id': student_id,
                        'error': str(e)
                    })
        
        return Response({
            'successful': len(results),
            'failed': len(errors),
            'results': results,
            'errors': errors
        })

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrTeacher])
    def submit(self, request, pk=None):
        grade_record = self.get_object()
        
        if grade_record.status == GradeStatus.APPROVED:
            return Response(
                {'error': '成绩已审核，无法提交'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        is_allowed, message = self.check_grade_submit_allowed(grade_record.course_offering)
        if not is_allowed:
            return Response(
                {'error': message or '成绩提交不在有效时间内'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        grade_record.status = GradeStatus.SUBMITTED
        grade_record.submitted_by = request.user
        grade_record.submitted_at = timezone.now()
        grade_record.save()
        
        return Response({'message': '成绩已提交'})

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrStaff])
    def pending_approval(self, request):
        grade_records = self.get_queryset().filter(status=GradeStatus.SUBMITTED)
        serializer = self.get_serializer(grade_records, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def approve(self, request, pk=None):
        grade_record = self.get_object()
        
        if grade_record.status != GradeStatus.SUBMITTED:
            return Response(
                {'error': '只有已提交状态的成绩可以审核'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        grade_record.status = GradeStatus.APPROVED
        grade_record.approved_by = request.user
        grade_record.approved_at = timezone.now()
        grade_record.save()
        
        if grade_record.enrollment:
            enrollment = grade_record.enrollment
            enrollment.grade = grade_record.total_score
            enrollment.grade_points = grade_record.grade_points
            enrollment.save(update_fields=['grade', 'grade_points', 'updated_at'])
        
        return Response({'message': '成绩已审核通过'})

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def reject(self, request, pk=None):
        grade_record = self.get_object()
        
        if grade_record.status != GradeStatus.SUBMITTED:
            return Response(
                {'error': '只有已提交状态的成绩可以驳回'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        reject_reason = request.data.get('reject_reason', '')
        if not reject_reason:
            return Response(
                {'error': '请提供驳回原因'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        grade_record.status = GradeStatus.REJECTED
        grade_record.approved_by = request.user
        grade_record.approved_at = timezone.now()
        grade_record.reject_reason = reject_reason
        grade_record.save()
        
        notification = Notification.objects.create(
            title="成绩被驳回",
            content=f"您提交的课程 \"{grade_record.course_offering.course.name}\" 成绩被驳回。驳回原因：{reject_reason}",
            notification_type=NotificationType.GRADE,
            priority=NotificationPriority.HIGH,
            receiver=grade_record.course_offering.teacher,
            related_model='GradeRecord',
            related_object_id=grade_record.id
        )
        process_notification.delay(notification.id)
        
        return Response({'message': '成绩已驳回'})

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrTeacher])
    def by_course(self, request):
        course_offering_id = request.query_params.get('course_offering')
        if not course_offering_id:
            return Response(
                {'error': '请提供课程开设ID'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        grade_records = self.get_queryset().filter(course_offering_id=course_offering_id)
        serializer = self.get_serializer(grade_records, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrTeacher])
    def get_grade_template(self, request):
        course_offering_id = request.query_params.get('course_offering')
        if not course_offering_id:
            return Response(
                {'error': '请提供课程开设ID'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            course_offering = CourseOffering.objects.get(pk=course_offering_id)
        except CourseOffering.DoesNotExist:
            return Response(
                {'error': '课程开设不存在'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        enrollments = Enrollment.objects.filter(
            course_offering=course_offering,
            status=EnrollmentStatus.ENROLLED
        ).select_related('student')
        
        template = []
        for enrollment in enrollments:
            template.append({
                'student_id': enrollment.student.id,
                'student_name': enrollment.student.get_full_name(),
                'student_number': enrollment.student.student_id,
                'usual_score': None,
                'midterm_score': None,
                'final_score': None,
                'practice_score': None,
                'experiment_score': None
            })
        
        return Response({
            'course_offering': str(course_offering),
            'semester': str(course_offering.semester),
            'grade_submit_deadline': course_offering.semester.grade_submit_deadline,
            'students': template
        })


class GradeWeightViewSet(viewsets.ModelViewSet):
    queryset = GradeWeight.objects.select_related(
        'course_offering', 'course_offering__course', 'created_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]
    serializer_class = GradeWeightSerializer
    filterset_fields = ['course_offering']
    ordering_fields = ['-created_at']

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_teacher:
            queryset = queryset.filter(course_offering__teacher=user)
        
        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save()


class GradeArchiveViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = GradeArchive.objects.select_related(
        'semester', 'course_offering', 'archived_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated, IsAdminOrStaff]
    serializer_class = GradeArchiveSerializer
    filterset_fields = ['semester', 'course_offering']
    search_fields = ['archive_number', 'course_offering__course__name']
    ordering_fields = ['-created_at']

    @action(detail=True, methods=['post'])
    def archive(self, request, pk=None):
        from core.utils import generate_unique_code
        
        semester_id = request.data.get('semester_id')
        course_offering_id = request.data.get('course_offering_id')
        
        if not semester_id or not course_offering_id:
            return Response(
                {'error': '请提供学期ID和课程开设ID'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            semester = Semester.objects.get(pk=semester_id)
            course_offering = CourseOffering.objects.get(pk=course_offering_id)
        except (Semester.DoesNotExist, CourseOffering.DoesNotExist):
            return Response(
                {'error': '学期或课程不存在'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        grade_records = GradeRecord.objects.filter(
            course_offering=course_offering,
            status=GradeStatus.APPROVED
        )
        
        archive = GradeArchive.objects.create(
            semester=semester,
            course_offering=course_offering,
            archive_number=generate_unique_code('GRA', 8),
            grade_count=grade_records.count(),
            archived_by=request.user,
            description=request.data.get('description', '')
        )
        
        grade_records.update(status=GradeStatus.ARCHIVED, archived_by=request.user, archived_at=timezone.now())
        
        return Response({
            'message': '成绩已归档',
            'archive': GradeArchiveSerializer(archive).data
        })


class GradeChangeRequestViewSet(viewsets.ModelViewSet):
    queryset = GradeChangeRequest.objects.select_related(
        'grade_record', 'grade_record__course_offering', 'grade_record__student',
        'requested_by', 'processed_by'
    ).all()
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = GradeChangeRequestSerializer
    filterset_fields = ['status']
    ordering_fields = ['-created_at']

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        
        if user.is_student:
            queryset = queryset.filter(requested_by=user)
        elif user.is_teacher:
            queryset = queryset.filter(
                grade_record__course_offering__teacher=user
            )
        
        return queryset

    def perform_create(self, serializer):
        grade_record = serializer.validated_data['grade_record']
        
        if grade_record.status != GradeStatus.APPROVED:
            from rest_framework.exceptions import ValidationError
            raise ValidationError('只能申请修改已审核的成绩')
        
        serializer.save(
            requested_by=self.request.user,
            status='pending',
            original_usual_score=grade_record.usual_score,
            original_midterm_score=grade_record.midterm_score,
            original_final_score=grade_record.final_score,
            original_total_score=grade_record.total_score
        )

    @action(detail=False, methods=['get'], permission_classes=[IsAdminOrStaff])
    def pending(self, request):
        requests = self.get_queryset().filter(status='pending')
        serializer = self.get_serializer(requests, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def approve(self, request, pk=None):
        change_request = self.get_object()
        
        if change_request.status != 'pending':
            return Response(
                {'error': '只有待审批状态的申请可以处理'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        with transaction.atomic():
            grade_record = change_request.grade_record
            
            if change_request.new_usual_score is not None:
                grade_record.usual_score = change_request.new_usual_score
            if change_request.new_midterm_score is not None:
                grade_record.midterm_score = change_request.new_midterm_score
            if change_request.new_final_score is not None:
                grade_record.final_score = change_request.new_final_score
            if change_request.new_total_score is not None:
                grade_record.total_score = change_request.new_total_score
            
            grade_record.status = GradeStatus.SUBMITTED
            grade_record.save()
            
            change_request.status = 'approved'
            change_request.processed_by = request.user
            change_request.processed_at = timezone.now()
            change_request.save()
        
        return Response({'message': '成绩修改申请已批准'})

    @action(detail=True, methods=['post'], permission_classes=[IsAdminOrStaff])
    def reject(self, request, pk=None):
        change_request = self.get_object()
        
        if change_request.status != 'pending':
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
        
        change_request.status = 'rejected'
        change_request.processed_by = request.user
        change_request.processed_at = timezone.now()
        change_request.reject_reason = reject_reason
        change_request.save()
        
        return Response({'message': '成绩修改申请已驳回'})
