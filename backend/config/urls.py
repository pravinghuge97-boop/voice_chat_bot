from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static
from apps.ai_calling.views import AIChatView
from apps.uploads.views import PublicUploadView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('apps.accounts.urls')),
    path('api/leads/', include('apps.leads.urls')),
    path('api/call/', include('apps.ai_calling.urls')),
    path('api/uploads/', include('apps.uploads.urls')),
    path('api/ai-chat/', AIChatView.as_view(), name='ai-chat-root'),
    path('api/upload/', PublicUploadView.as_view(), name='upload-root'),
    path('api/dashboard/', include('apps.dashboard.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
