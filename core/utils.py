import hashlib
import re
from datetime import datetime, timedelta
from django.utils import timezone
from django.core.exceptions import ValidationError


def generate_unique_code(prefix='', length=8):
    import random
    import string
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_part = ''.join(random.choices(string.digits, k=length))
    if prefix:
        return f"{prefix}{timestamp[-4:]}{random_part}"
    return f"{timestamp}{random_part}"


def calculate_grade_points(score):
    if score is None:
        return None
    if score >= 90:
        return 4.0
    elif score >= 85:
        return 3.7
    elif score >= 82:
        return 3.3
    elif score >= 78:
        return 3.0
    elif score >= 75:
        return 2.7
    elif score >= 72:
        return 2.3
    elif score >= 68:
        return 2.0
    elif score >= 64:
        return 1.5
    elif score >= 60:
        return 1.0
    else:
        return 0.0


def calculate_weighted_score(scores, weights):
    total = 0
    total_weight = 0
    
    for key, score in scores.items():
        if score is not None and weights.get(key, 0) > 0:
            total += score * weights[key]
            total_weight += weights[key]
    
    if total_weight > 0:
        return round(total, 1)
    return None


def check_time_conflict(time1_start, time1_end, time2_start, time2_end):
    return not (time1_end <= time2_start or time1_start >= time2_end)


def get_semester_by_date(date=None):
    if date is None:
        date = timezone.now().date()
    
    from curriculum.models import Semester
    try:
        return Semester.objects.get(start_date__lte=date, end_date__gte=date)
    except Semester.DoesNotExist:
        return None


def get_active_semester():
    from curriculum.models import Semester
    return Semester.objects.filter(is_active=True).first()


def generate_qr_code(data, size=200):
    try:
        import qrcode
        from io import BytesIO
        from django.core.files.base import ContentFile
        
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        if size:
            img = img.resize((size, size))
        
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        
        return ContentFile(buffer.getvalue(), name=f"qr_{generate_unique_code()}.png")
    except ImportError:
        return None


class SimplePlagiarismChecker:
    def __init__(self, threshold=0.3):
        self.threshold = threshold
    
    def preprocess(self, text):
        if not text:
            return ''
        text = text.lower()
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
    
    def get_ngrams(self, text, n=3):
        text = self.preprocess(text)
        if len(text) < n:
            return set([text])
        return set([text[i:i+n] for i in range(len(text) - n + 1)])
    
    def get_word_ngrams(self, text, n=2):
        text = self.preprocess(text)
        words = text.split()
        if len(words) < n:
            return set([' '.join(words)])
        return set([' '.join(words[i:i+n]) for i in range(len(words) - n + 1)])
    
    def calculate_similarity(self, text1, text2):
        if not text1 or not text2:
            return 0.0
        
        ngrams1 = self.get_ngrams(text1)
        ngrams2 = self.get_ngrams(text2)
        
        word_ngrams1 = self.get_word_ngrams(text1)
        word_ngrams2 = self.get_word_ngrams(text2)
        
        if not ngrams1 or not ngrams2:
            char_sim = 0.0
        else:
            char_intersection = ngrams1.intersection(ngrams2)
            char_union = ngrams1.union(ngrams2)
            char_sim = len(char_intersection) / len(char_union) if char_union else 0.0
        
        if not word_ngrams1 or not word_ngrams2:
            word_sim = 0.0
        else:
            word_intersection = word_ngrams1.intersection(word_ngrams2)
            word_union = word_ngrams1.union(word_ngrams2)
            word_sim = len(word_intersection) / len(word_union) if word_union else 0.0
        
        similarity = (char_sim * 0.4 + word_sim * 0.6)
        
        return round(similarity, 4)
    
    def is_similar(self, text1, text2):
        return self.calculate_similarity(text1, text2) >= self.threshold
    
    def check_against_corpus(self, text, corpus):
        results = []
        for item_id, item_text in corpus.items():
            similarity = self.calculate_similarity(text, item_text)
            if similarity >= self.threshold:
                results.append({
                    'id': item_id,
                    'similarity': similarity,
                    'is_duplicate': similarity >= self.threshold
                })
        
        return sorted(results, key=lambda x: x['similarity'], reverse=True)


class RoomResourceManager:
    @staticmethod
    def check_room_availability(room, date, start_time, end_time, exclude_schedule_id=None):
        from resources.models import Schedule, RoomLock
        
        schedules = Schedule.objects.filter(
            room=room,
            start_week__lte=date.isocalendar()[1],
            end_week__gte=date.isocalendar()[1],
            time_slot__start_time__lt=end_time,
            time_slot__end_time__gt=start_time
        )
        
        if exclude_schedule_id:
            schedules = schedules.exclude(id=exclude_schedule_id)
        
        if schedules.exists():
            return False, [f'已有排课: {s.course_offering.course.name}' for s in schedules]
        
        locks = RoomLock.objects.filter(
            room=room,
            is_active=True,
            start_week__lte=date.isocalendar()[1],
            end_week__gte=date.isocalendar()[1]
        )
        
        if locks.exists():
            return False, [f'教室已锁定: {l.reason}' for l in locks]
        
        return True, []
    
    @staticmethod
    def get_available_rooms(date, start_time, end_time, room_type=None, capacity=None, department=None):
        from resources.models import Room, Schedule, RoomLock
        
        rooms = Room.objects.filter(is_active=True)
        
        if room_type:
            rooms = rooms.filter(room_type=room_type)
        
        if capacity:
            rooms = rooms.filter(capacity__gte=capacity)
        
        if department:
            rooms = rooms.filter(department=department)
        
        week_number = date.isocalendar()[1]
        
        conflicting_schedules = Schedule.objects.filter(
            start_week__lte=week_number,
            end_week__gte=week_number,
            time_slot__start_time__lt=end_time,
            time_slot__end_time__gt=start_time
        ).values_list('room_id', flat=True)
        
        conflicting_locks = RoomLock.objects.filter(
            is_active=True,
            start_week__lte=week_number,
            end_week__gte=week_number
        ).values_list('room_id', flat=True)
        
        conflicting_room_ids = set(conflicting_schedules) | set(conflicting_locks)
        
        available_rooms = rooms.exclude(id__in=conflicting_room_ids)
        
        return available_rooms
