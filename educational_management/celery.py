import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'educational_management.settings')

app = Celery('educational_management')

app.config_from_object('django.conf:settings', namespace='CELERY')

app.autodiscover_tasks()

app.conf.beat_schedule = {
    'check-reminders-every-hour': {
        'task': 'notifications.tasks.check_reminders',
        'schedule': crontab(minute=0),
    },
    'check-semester-deadlines-daily': {
        'task': 'notifications.tasks.check_semester_deadlines',
        'schedule': crontab(hour=9, minute=0),
    },
    'check-pending-approvals-daily': {
        'task': 'core.tasks.check_pending_approvals',
        'schedule': crontab(hour=10, minute=0),
    },
    'cleanup-old-notifications-weekly': {
        'task': 'notifications.tasks.cleanup_old_notifications',
        'schedule': crontab(day_of_week=0, hour=2, minute=0),
    },
}

app.conf.timezone = 'Asia/Shanghai'
