from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/accounts/', include('accounts.urls')),
    path('api/curriculum/', include('curriculum.urls')),
    path('api/resources/', include('resources.urls')),
    path('api/enrollment/', include('enrollment.urls')),
    path('api/grades/', include('grades.urls')),
    path('api/achievements/', include('achievements.urls')),
    path('api/lab-reservation/', include('lab_reservation.urls')),
    path('api/notifications/', include('notifications.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
