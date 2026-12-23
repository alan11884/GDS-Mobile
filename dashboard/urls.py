from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard_index, name='dashboard'),
    path('mapa-servicios/', views.mapa_index, name='mapa.index'),
    path('notifications/', views.notifications_index, name='notifications.index'),
    path('notifications/<int:pk>/open/', views.notification_open, name='notifications.open'),
    path('notifications/read-all/', views.notifications_mark_all_read, name='notifications.readAll'),
    path('notifications/feed/', views.notifications_feed, name='notifications.feed'),
    path('gds-notifications-sw.js', views.notification_service_worker, name='notifications.serviceWorker'),
]
