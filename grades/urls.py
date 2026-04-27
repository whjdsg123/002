from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    GradeRecordViewSet, GradeWeightViewSet, GradeArchiveViewSet,
    GradeChangeRequestViewSet
)

router = DefaultRouter()
router.register(r'records', GradeRecordViewSet, basename='grade-record')
router.register(r'weights', GradeWeightViewSet, basename='grade-weight')
router.register(r'archives', GradeArchiveViewSet, basename='grade-archive')
router.register(r'change-requests', GradeChangeRequestViewSet, basename='grade-change-request')

urlpatterns = [
    path('', include(router.urls)),
]
