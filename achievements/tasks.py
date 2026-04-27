from __future__ import absolute_import, unicode_literals
from celery import shared_task
from django.utils import timezone
import logging
from core.utils import SimplePlagiarismChecker, generate_unique_code

logger = logging.getLogger(__name__)


@shared_task
def run_plagiarism_check(plagiarism_check_id):
    from .models import PlagiarismCheck, TeachingAchievement, AchievementStatus
    
    try:
        check = PlagiarismCheck.objects.get(id=plagiarism_check_id)
        achievement = check.achievement
        
        check.status = 'running'
        check.started_at = timezone.now()
        check.save(update_fields=['status', 'started_at'])
        
        achievement.status = AchievementStatus.CHECKING
        achievement.checked_at = timezone.now()
        achievement.save(update_fields=['status', 'checked_at'])
        
        checker = SimplePlagiarismChecker(threshold=float(check.threshold))
        
        text_to_check = ""
        if achievement.title:
            text_to_check += achievement.title + " "
        if achievement.abstract_text:
            text_to_check += achievement.abstract_text + " "
        if achievement.description:
            text_to_check += achievement.description
        
        if not text_to_check.strip():
            check.status = 'failed'
            check.error_message = "没有可用于查重的文本内容"
            check.save(update_fields=['status', 'error_message'])
            
            achievement.status = AchievementStatus.PENDING_REVIEW
            achievement.save(update_fields=['status'])
            
            logger.warning(f"Plagiarism check {check.id} failed: no text content")
            return {'error': 'No text content for plagiarism check'}
        
        other_achievements = TeachingAchievement.objects.exclude(
            id=achievement.id
        ).filter(
            status__in=[AchievementStatus.PENDING_REVIEW, AchievementStatus.APPROVED]
        )
        
        corpus = {}
        for other in other_achievements:
            other_text = ""
            if other.title:
                other_text += other.title + " "
            if other.abstract_text:
                other_text += other.abstract_text + " "
            if other.description:
                other_text += other.description
            
            if other_text.strip():
                corpus[other.id] = other_text
        
        results = checker.check_against_corpus(text_to_check, corpus)
        
        max_similarity = 0.0
        similar_ids = []
        result_details = {
            'similar_achievements': [],
            'total_checked': len(corpus),
            'threshold': float(check.threshold)
        }
        
        for result in results:
            similar_achievement = TeachingAchievement.objects.get(id=result['id'])
            result_details['similar_achievements'].append({
                'id': similar_achievement.id,
                'title': similar_achievement.title,
                'submitter': similar_achievement.submitter.get_full_name(),
                'similarity': float(result['similarity'])
            })
            
            if result['similarity'] > max_similarity:
                max_similarity = result['similarity']
            
            if result['is_duplicate']:
                similar_ids.append(result['id'])
        
        check.similarity_score = max_similarity
        check.result_details = result_details
        check.is_duplicate = max_similarity >= float(check.threshold)
        check.status = 'completed'
        check.completed_at = timezone.now()
        check.save(update_fields=[
            'similarity_score', 'result_details', 'is_duplicate',
            'status', 'completed_at'
        ])
        
        if similar_ids:
            for similar_id in similar_ids:
                try:
                    similar_achievement = TeachingAchievement.objects.get(id=similar_id)
                    check.similar_achievements.add(similar_achievement)
                except TeachingAchievement.DoesNotExist:
                    pass
        
        if check.is_duplicate:
            achievement.status = AchievementStatus.DUPLICATE
            achievement.save(update_fields=['status'])
            
            send_plagiarism_alert.delay(achievement.id, max_similarity)
        else:
            achievement.status = AchievementStatus.PENDING_REVIEW
            achievement.save(update_fields=['status'])
        
        logger.info(f"Plagiarism check {check.id} completed. Max similarity: {max_similarity}")
        
        return {
            'check_id': check.id,
            'similarity_score': float(max_similarity),
            'is_duplicate': check.is_duplicate,
            'similar_count': len(results)
        }
    
    except PlagiarismCheck.DoesNotExist:
        logger.error(f"PlagiarismCheck {plagiarism_check_id} not found")
        return {'error': 'PlagiarismCheck not found'}
    except Exception as e:
        logger.error(f"Plagiarism check failed: {str(e)}")
        try:
            check.status = 'failed'
            check.error_message = str(e)
            check.save(update_fields=['status', 'error_message'])
        except:
            pass
        return {'error': str(e)}


@shared_task
def send_plagiarism_alert(achievement_id, similarity_score):
    from .models import TeachingAchievement
    from notifications.models import Notification, NotificationType, NotificationPriority
    from notifications.tasks import process_notification
    
    try:
        achievement = TeachingAchievement.objects.get(id=achievement_id)
        
        notification = Notification.objects.create(
            title=f"教学成果查重结果提醒",
            content=f"您提交的教学成果 \"{achievement.title}\" 查重结果为：相似度 {similarity_score*100:.1f}%，疑似重复。请修改后重新提交或联系教务处说明情况。",
            notification_type=NotificationType.ACHIEVEMENT,
            priority=NotificationPriority.HIGH,
            receiver=achievement.submitter,
            related_model='TeachingAchievement',
            related_object_id=achievement.id
        )
        
        process_notification.delay(notification.id)
        
        return {'notification_id': notification.id}
    except TeachingAchievement.DoesNotExist:
        logger.error(f"TeachingAchievement {achievement_id} not found")
        return {'error': 'TeachingAchievement not found'}


@shared_task
def batch_plagiarism_check(achievement_ids):
    from .models import TeachingAchievement, PlagiarismCheck, AchievementStatus
    
    results = []
    
    for achievement_id in achievement_ids:
        try:
            achievement = TeachingAchievement.objects.get(id=achievement_id)
            
            if achievement.status != AchievementStatus.SUBMITTED:
                results.append({
                    'achievement_id': achievement_id,
                    'error': 'Achievement not in SUBMITTED status'
                })
                continue
            
            check = PlagiarismCheck.objects.create(
                achievement=achievement,
                check_id=generate_unique_code('PC', 6),
                threshold=0.30
            )
            
            task_result = run_plagiarism_check.delay(check.id)
            
            results.append({
                'achievement_id': achievement_id,
                'check_id': check.id,
                'task_id': task_result.id
            })
        except TeachingAchievement.DoesNotExist:
            results.append({
                'achievement_id': achievement_id,
                'error': 'TeachingAchievement not found'
            })
        except Exception as e:
            results.append({
                'achievement_id': achievement_id,
                'error': str(e)
            })
    
    return results
