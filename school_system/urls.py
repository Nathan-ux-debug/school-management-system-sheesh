"""
URL configuration for school_system project.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import include, path


def healthz(request):
    """Return HTTP 200 JSON status for health check probes."""
    return JsonResponse({'status': 'ok'})


urlpatterns = [
    path('healthz/', healthz, name='healthz'),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('enrollment/', include('enrollment.urls')),
    path('attendance/', include('attendance.urls')),
    path('grading/', include('grading.urls')),
    path('learning/', include('learninghub.urls')),
    path('exams/', include('exams.urls')),
    path('campus/', include('campus.urls')),
    path('finance/', include('finance.urls')),
    path('', lambda request: redirect('dashboard_redirect' if request.user.is_authenticated else 'login'), name='home'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
