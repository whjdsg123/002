from __future__ import absolute_import, unicode_literals
from celery import shared_task
from django.utils import timezone
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)


@shared_task
def check_pending_approvals():
    from resources.models import ScheduleChange
    from enrollment.models import DropRequest
    from grades.models import GradeChangeRequest
    from lab_reservation.models import Reservation, ReservationStatus
    from notifications.models import Notification, NotificationType, NotificationPriority
    from notifications.tasks import process_notification
    from accounts.models import User, UserRole
    
    logger.info("Checking pending approvals...")
    
    now = timezone.now()
    
    staff_users = User.objects.filter(role=UserRole.STAFF, is_active=True)
    staff_ids = list(staff_users.values_list('id', flat=True))
    
    schedule_changes = ScheduleChange.objects.filter(status='pending')
    for change in schedule_changes:
        pending_hours = (now - change.created_at).total_seconds() / 3600
        
        if pending_hours >= 24:
            if not change.reminder_sent:
                from notifications.tasks import create_notification_for_users
                
                if staff_ids:
                    create_notification_for_users.delay(
                        user_ids=staff_ids,
                        title=f"调课申请待审批提醒",
                        content=f"调课申请 #{change.id} 已待审批超过24小时。原排课: {change.schedule}。请尽快处理。",
                        notification_type=NotificationType.SYSTEM,
                        priority=NotificationPriority.HIGH,
                        related_model='ScheduleChange',
                        related_object_id=change.id
                    )
                    
                    change.reminder_sent = True
                    change.save(update_fields=['reminder_sent'])
                    
                    logger.info(f"Approval reminder sent for schedule change: {change.id}")
    
    drop_requests = DropRequest.objects.filter(status='pending')
    for request in drop_requests:
        pending_hours = (now - request.created_at).total_seconds() / 3600
        
        if pending_hours >= 24:
            if staff_ids:
                from notifications.tasks import create_notification_for_users
                
                create_notification_for_users.delay(
                    user_ids=staff_ids,
                    title=f"退课申请待审批提醒",
                    content=f"退课申请 #{request.id} 已待审批超过24小时。学生: {request.student.get_full_name()}，课程: {request.enrollment.course_offering.course.name}。请尽快处理。",
                    notification_type=NotificationType.SYSTEM,
                    priority=NotificationPriority.HIGH,
                    related_model='DropRequest',
                    related_object_id=request.id
                )
                
                logger.info(f"Approval reminder sent for drop request: {request.id}")
    
    grade_change_requests = GradeChangeRequest.objects.filter(status='pending')
    for request in grade_change_requests:
        pending_hours = (now - request.created_at).total_seconds() / 3600
        
        if pending_hours >= 24:
            if staff_ids:
                from notifications.tasks import create_notification_for_users
                
                create_notification_for_users.delay(
                    user_ids=staff_ids,
                    title=f"成绩修改申请待审批提醒",
                    content=f"成绩修改申请 #{request.id} 已待审批超过24小时。学生: {request.grade_record.student.get_full_name()}，课程: {request.grade_record.course_offering.course.name}。请尽快处理。",
                    notification_type=NotificationType.SYSTEM,
                    priority=NotificationPriority.HIGH,
                    related_model='GradeChangeRequest',
                    related_object_id=request.id
                )
                
                logger.info(f"Approval reminder sent for grade change request: {request.id}")
    
    lab_reservations = Reservation.objects.filter(status=ReservationStatus.PENDING)
    for reservation in lab_reservations:
        pending_hours = (now - reservation.created_at).total_seconds() / 3600
        
        if pending_hours >= 24:
            if reservation.lab.manager:
                manager_id = reservation.lab.manager.id
                from notifications.tasks import create_notification_for_users
                
                create_notification_for_users.delay(
                    user_ids=[manager_id],
                    title=f"实验室预约待审批提醒",
                    content=f"实验室预约 #{reservation.id} 已待审批超过24小时。实验室: {reservation.lab.name}，预约人: {reservation.requester.get_full_name()}，日期: {reservation.date}。请尽快处理。",
                    notification_type=NotificationType.SYSTEM,
                    priority=NotificationPriority.HIGH,
                    related_model='Reservation',
                    related_object_id=reservation.id
                )
                
                logger.info(f"Approval reminder sent for reservation: {reservation.id}")
    
    logger.info("Pending approvals check completed")
    return True


@shared_task
def check_expired_reservations():
    from lab_reservation.models import Reservation, ReservationStatus, CheckInStatus
    from django.utils import timezone
    
    logger.info("Checking expired reservations...")
    
    now = timezone.now()
    today = now.date()
    
    expired_reservations = Reservation.objects.filter(
        status=ReservationStatus.APPROVED,
        check_in_status=CheckInStatus.NOT_CHECKED,
        date__lt=today
    )
    
    count = expired_reservations.update(status=ReservationStatus.COMPLETED)
    
    logger.info(f"Marked {count} expired reservations as completed")
    return count


@shared_task
def generate_daily_reports():
    from curriculum.models import Semester
    from enrollment.models import Enrollment, EnrollmentStatus
    from grades.models import GradeRecord, GradeStatus
    import logging
    
    logger = logging.getLogger(__name__)
    logger.info("Generating daily reports...")
    
    active_semester = Semester.objects.filter(is_active=True).first()
    
    if active_semester:
        total_enrollments = Enrollment.objects.filter(
            course_offering__semester=active_semester,
            status=EnrollmentStatus.ENROLLED
        ).count()
        
        submitted_grades = GradeRecord.objects.filter(
            course_offering__semester=active_semester,
            status=GradeStatus.SUBMITTED
        ).count()
        
        approved_grades = GradeRecord.objects.filter(
            course_offering__semester=active_semester,
            status=GradeStatus.APPROVED
        ).count()
        
        logger.info(f"Daily Report for {active_semester.name}:")
        logger.info(f"  - Total enrollments: {total_enrollments}")
        logger.info(f"  - Submitted grades: {submitted_grades}")
        logger.info(f"  - Approved grades: {approved_grades}")
    
    logger.info("Daily reports generated")
    return True
