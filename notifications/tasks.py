from __future__ import absolute_import, unicode_literals
from celery import shared_task
from django.utils import timezone
from django.conf import settings
from django.core.mail import send_mail as django_send_mail
from django.template import Template, Context
import logging

logger = logging.getLogger(__name__)


@shared_task
def send_email_notification(subject, message, recipient_list, html_message=None):
    try:
        from_email = settings.DEFAULT_FROM_EMAIL if hasattr(settings, 'DEFAULT_FROM_EMAIL') else 'no-reply@example.com'
        
        result = django_send_mail(
            subject=subject,
            message=message,
            from_email=from_email,
            recipient_list=recipient_list,
            html_message=html_message,
            fail_silently=False,
        )
        
        logger.info(f"Email sent to {recipient_list}: {result}")
        return result
    except Exception as e:
        logger.error(f"Failed to send email: {str(e)}")
        return 0


@shared_task
def send_in_app_notification(notification_id):
    from .models import Notification, NotificationLog
    
    try:
        notification = Notification.objects.get(id=notification_id)
        notification.is_sent = True
        notification.save(update_fields=['is_sent'])
        
        NotificationLog.objects.create(
            notification=notification,
            receiver=notification.receiver,
            channel='in_app',
            status='success',
            sent_at=timezone.now()
        )
        
        logger.info(f"In-app notification {notification_id} sent to {notification.receiver.username}")
        return True
    except Notification.DoesNotExist:
        logger.error(f"Notification {notification_id} not found")
        return False
    except Exception as e:
        logger.error(f"Failed to send in-app notification: {str(e)}")
        return False


@shared_task
def send_sms_notification(phone_number, message):
    try:
        logger.info(f"SMS sent to {phone_number}: {message}")
        return True
    except Exception as e:
        logger.error(f"Failed to send SMS: {str(e)}")
        return False


@shared_task
def process_notification(notification_id):
    from .models import Notification, NotificationLog
    
    try:
        notification = Notification.objects.get(id=notification_id)
        
        results = {}
        
        if notification.send_via_in_app if hasattr(notification, 'send_via_in_app') else True:
            send_in_app_notification.delay(notification_id)
            results['in_app'] = 'queued'
        
        if notification.send_via_email and notification.receiver.email:
            subject = notification.title
            message = notification.content
            send_email_notification.delay(
                subject=subject,
                message=message,
                recipient_list=[notification.receiver.email]
            )
            notification.email_sent = True
            notification.email_sent_at = timezone.now()
            results['email'] = 'queued'
            
            NotificationLog.objects.create(
                notification=notification,
                receiver=notification.receiver,
                channel='email',
                status='success',
                sent_at=timezone.now()
            )
        
        if notification.send_via_sms and notification.receiver.phone:
            message = f"{notification.title}\n{notification.content[:200]}"
            send_sms_notification.delay(
                phone_number=notification.receiver.phone,
                message=message
            )
            notification.sms_sent = True
            notification.sms_sent_at = timezone.now()
            results['sms'] = 'queued'
            
            NotificationLog.objects.create(
                notification=notification,
                receiver=notification.receiver,
                channel='sms',
                status='success',
                sent_at=timezone.now()
            )
        
        notification.save(update_fields=['email_sent', 'email_sent_at', 'sms_sent', 'sms_sent_at'])
        
        return results
    except Notification.DoesNotExist:
        logger.error(f"Notification {notification_id} not found")
        return {'error': 'Notification not found'}
    except Exception as e:
        logger.error(f"Failed to process notification: {str(e)}")
        return {'error': str(e)}


@shared_task
def create_notification_for_users(user_ids, title, content, notification_type='system', priority='medium', **kwargs):
    from .models import Notification
    from accounts.models import User
    
    notification_ids = []
    
    for user_id in user_ids:
        try:
            user = User.objects.get(id=user_id)
            notification = Notification.objects.create(
                title=title,
                content=content,
                notification_type=notification_type,
                priority=priority,
                receiver=user,
                **kwargs
            )
            notification_ids.append(notification.id)
            process_notification.delay(notification.id)
        except User.DoesNotExist:
            logger.error(f"User {user_id} not found")
            continue
    
    return notification_ids


@shared_task
def check_reminders():
    from .models import TodoItem, NotificationType, NotificationPriority
    from curriculum.models import Semester
    from django.utils import timezone
    from datetime import timedelta
    
    logger.info("Checking reminders...")
    
    now = timezone.now()
    
    pending_todos = TodoItem.objects.filter(
        status='pending',
        due_date__isnull=False
    )
    
    for todo in pending_todos:
        due_datetime = None
        if todo.due_time:
            due_datetime = timezone.make_aware(
                timezone.datetime.combine(todo.due_date, todo.due_time)
            )
        else:
            due_datetime = timezone.make_aware(
                timezone.datetime.combine(todo.due_date, timezone.datetime.max.time())
            )
        
        time_until_due = due_datetime - now
        
        if time_until_due <= timedelta(hours=24) and time_until_due > timedelta(hours=0):
            if not todo.reminder_sent:
                from notifications.models import Notification
                notification = Notification.objects.create(
                    title=f"待办事项提醒: {todo.title}",
                    content=f"您的待办事项 \"{todo.title}\" 将在 {time_until_due.seconds // 3600} 小时后截止。",
                    notification_type=NotificationType.TODO,
                    priority=NotificationPriority.HIGH,
                    receiver=todo.assignee,
                    related_model='TodoItem',
                    related_object_id=todo.id,
                    action_url=todo.action_url
                )
                process_notification.delay(notification.id)
                
                todo.reminder_sent = True
                todo.reminder_sent_at = now
                todo.save(update_fields=['reminder_sent', 'reminder_sent_at'])
                
                logger.info(f"Reminder sent for todo: {todo.id}")
        
        if time_until_due < timedelta(hours=0):
            if not todo.overdue_reminder_sent:
                from notifications.models import Notification
                notification = Notification.objects.create(
                    title=f"待办事项已逾期: {todo.title}",
                    content=f"您的待办事项 \"{todo.title}\" 已逾期 {abs(time_until_due).seconds // 3600} 小时。",
                    notification_type=NotificationType.TODO,
                    priority=NotificationPriority.URGENT,
                    receiver=todo.assignee,
                    related_model='TodoItem',
                    related_object_id=todo.id,
                    action_url=todo.action_url
                )
                process_notification.delay(notification.id)
                
                todo.overdue_reminder_sent = True
                todo.save(update_fields=['overdue_reminder_sent'])
                
                logger.info(f"Overdue reminder sent for todo: {todo.id}")
    
    active_semester = Semester.objects.filter(is_active=True).first()
    if active_semester:
        check_semester_deadlines.delay(active_semester.id)
    
    logger.info("Reminder check completed")
    return True


@shared_task
def check_semester_deadlines(semester_id):
    from .models import NotificationType, NotificationPriority
    from curriculum.models import Semester
    from accounts.models import User, UserRole
    from django.utils import timezone
    from datetime import timedelta
    
    try:
        semester = Semester.objects.get(id=semester_id)
        now = timezone.now().date()
        
        if semester.enrollment_end:
            days_until_enrollment = (semester.enrollment_end - now).days
            
            if days_until_enrollment == 3:
                students = User.objects.filter(role=UserRole.STUDENT, is_active=True)
                student_ids = list(students.values_list('id', flat=True))
                
                create_notification_for_users.delay(
                    user_ids=student_ids,
                    title=f"选课截止提醒",
                    content=f"本学期 ({semester.name}) 选课将在3天后截止。请尽快完成选课。",
                    notification_type=NotificationType.ENROLLMENT,
                    priority=NotificationPriority.HIGH
                )
                
                logger.info(f"Enrollment deadline reminder sent for semester: {semester.id}")
        
        if semester.grade_submit_deadline:
            days_until_grade = (semester.grade_submit_deadline - now).days
            
            if days_until_grade == 3:
                teachers = User.objects.filter(role=UserRole.TEACHER, is_active=True)
                teacher_ids = list(teachers.values_list('id', flat=True))
                
                create_notification_for_users.delay(
                    user_ids=teacher_ids,
                    title=f"成绩提交截止提醒",
                    content=f"本学期 ({semester.name}) 成绩提交将在3天后截止。请尽快提交成绩。",
                    notification_type=NotificationType.GRADE,
                    priority=NotificationPriority.HIGH
                )
                
                logger.info(f"Grade submission deadline reminder sent for semester: {semester.id}")
        
        return True
    except Semester.DoesNotExist:
        logger.error(f"Semester {semester_id} not found")
        return False


@shared_task
def cleanup_old_notifications():
    from .models import Notification, NotificationLog
    from django.utils import timezone
    from datetime import timedelta
    
    logger.info("Cleaning up old notifications...")
    
    retention_days = 90
    cutoff_date = timezone.now() - timedelta(days=retention_days)
    
    old_notifications = Notification.objects.filter(created_at__lt=cutoff_date)
    notification_count = old_notifications.count()
    
    old_logs = NotificationLog.objects.filter(sent_at__lt=cutoff_date)
    log_count = old_logs.count()
    
    old_notifications.delete()
    old_logs.delete()
    
    logger.info(f"Cleaned up {notification_count} old notifications and {log_count} old logs")
    
    return {
        'notifications_deleted': notification_count,
        'logs_deleted': log_count
    }
