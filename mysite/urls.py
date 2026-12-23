from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # Django Admin
    path('admin/', admin.site.urls),

    # Auth (login, logout)
    path('', include('accounts.urls')),

    # Dashboard & Mapa de Servicios
    path('', include('dashboard.urls')),

    # Reportes Técnicos
    path('', include('reportes.urls')),

    # Site Surveys
    path('', include('site_survey.urls')),

    # Cotizaciones
    path('', include('cotizaciones.urls')),

    # Usuarios (admin only)
    path('', include('usuarios.urls')),

    # AI Assistant (analyze-survey, refine, process-audio)
    path('', include('ai_assistant.urls')),

    # Native Android API (independent from existing integrations)
    path('api/mobile/v1/', include('mobile_api.urls')),

    # External API for integrations
    path('api/v1/', include('external_api.urls')),
]

# Serve media files in development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

from mobile_api import warehouse
urlpatterns += [
    path('almacen/', warehouse.panel, name='warehouse'),
    path('almacen/<int:pk>/subir/', warehouse.upload, name='warehouse_upload'),
    path('almacen/<int:pk>/lista/', warehouse.download, name='warehouse_file'),
]

from mobile_api.material_flow import history
urlpatterns += [path('almacen/<int:pk>/movimientos/', history, name='material_history')]
