from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    EnrollmentViewSet, EnrollmentCartViewSet, DropRequestViewSet,
    CourseSelectionWindowViewSet
)

router = DefaultRouter()
router.register(r'enrollments', EnrollmentViewSet, basename='enrollment')
router.register(r'cart', EnrollmentCartViewSet, basename='enrollment-cart')
router.register(r'drop-requests', DropRequestViewSet, basename='drop-request')
router.register(r'selection-windows', CourseSelectionWindowViewSet, basename='selection-window')

urlpatterns = [
    path('', include(router.urls)),
]
