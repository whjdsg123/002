from rest_framework import serializers
from .models import TeachingAchievement, PlagiarismCheck, AchievementReview, AchievementArchive, AchievementType, AchievementStatus
from accounts.serializers import UserSerializer


class TeachingAchievementSerializer(serializers.ModelSerializer):
    submitter_name = serializers.CharField(source='submitter.get_full_name', read_only=True)
    co_authors_names = serializers.SerializerMethodField()
    department_name = serializers.CharField(source='department.name', read_only=True)
    achievement_type_display = serializers.CharField(source='get_achievement_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    processed_by_name = serializers.CharField(source='processed_by.get_full_name', read_only=True, allow_null=True)
    keywords_list = serializers.SerializerMethodField()
    
    class Meta:
        model = TeachingAchievement
        fields = [
            'id', 'title', 'achievement_type', 'achievement_type_display',
            'submitter', 'submitter_name', 'co_authors', 'co_authors_names',
            'department', 'department_name', 'description',
            'publisher', 'publication_date', 'isbn', 'page_count',
            'award_level', 'award_organization', 'award_date',
            'document', 'supporting_materials', 'abstract_text',
            'keywords', 'keywords_list', 'status', 'status_display',
            'submitted_at', 'checked_at', 'processed_by', 'processed_by_name',
            'processed_at', 'reject_reason', 'notes', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'submitter', 'status', 'submitted_at', 'checked_at',
            'processed_by', 'processed_at', 'created_at', 'updated_at'
        ]
    
    def get_co_authors_names(self, obj):
        return [user.get_full_name() for user in obj.co_authors.all()]
    
    def get_keywords_list(self, obj):
        return obj.get_keywords_list()


class TeachingAchievementListSerializer(serializers.ModelSerializer):
    submitter_name = serializers.CharField(source='submitter.get_full_name', read_only=True)
    achievement_type_display = serializers.CharField(source='get_achievement_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = TeachingAchievement
        fields = [
            'id', 'title', 'achievement_type', 'achievement_type_display',
            'submitter_name', 'publisher', 'publication_date', 'award_level',
            'status', 'status_display', 'submitted_at', 'created_at'
        ]


class PlagiarismCheckSerializer(serializers.ModelSerializer):
    achievement_title = serializers.CharField(source='achievement.title', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    is_similar = serializers.BooleanField(read_only=True)
    
    class Meta:
        model = PlagiarismCheck
        fields = [
            'id', 'achievement', 'achievement_title', 'check_id',
            'status', 'status_display', 'similarity_score', 'result_details',
            'similar_achievements', 'report_file', 'is_duplicate',
            'threshold', 'is_similar', 'started_at', 'completed_at',
            'error_message', 'created_at'
        ]
        read_only_fields = ['status', 'similarity_score', 'result_details', 'is_duplicate', 'started_at', 'completed_at', 'created_at']


class AchievementReviewSerializer(serializers.ModelSerializer):
    reviewer_name = serializers.CharField(source='reviewer.get_full_name', read_only=True)
    achievement_title = serializers.CharField(source='achievement.title', read_only=True)
    
    class Meta:
        model = AchievementReview
        fields = [
            'id', 'achievement', 'achievement_title', 'reviewer', 'reviewer_name',
            'review_comment', 'is_approved', 'review_date'
        ]
        read_only_fields = ['reviewer', 'review_date']


class AchievementArchiveSerializer(serializers.ModelSerializer):
    achievement_title = serializers.CharField(source='achievement.title', read_only=True)
    achievement_type_display = serializers.CharField(source='achievement.get_achievement_type_display', read_only=True)
    archived_by_name = serializers.CharField(source='archived_by.get_full_name', read_only=True, allow_null=True)
    
    class Meta:
        model = AchievementArchive
        fields = [
            'id', 'achievement', 'achievement_title', 'achievement_type_display',
            'archive_number', 'archive_date', 'archived_by', 'archived_by_name',
            'location', 'notes', 'created_at'
        ]
        read_only_fields = ['archived_by', 'created_at']


class AchievementSubmitSerializer(serializers.Serializer):
    achievement_id = serializers.IntegerField(required=True)


class BatchPlagiarismCheckSerializer(serializers.Serializer):
    achievement_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=True
    )
