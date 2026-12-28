from django.urls import path

from . import views


app_name = 'external_api'

urlpatterns = [
    path('health/', views.health, name='health'),
    path('site-surveys/', views.site_surveys_list, name='site_surveys.list'),
    path('site-surveys/<int:pk>/', views.site_survey_detail, name='site_surveys.detail'),
    path('quote-site-surveys', views.quote_site_surveys_list, name='quote_site_surveys.list.no_slash'),
    path('quote-site-surveys/', views.quote_site_surveys_list, name='quote_site_surveys.list'),
    path('quote-site-surveys/<int:pk>', views.quote_site_survey_detail, name='quote_site_surveys.detail.no_slash'),
    path('quote-site-surveys/<int:pk>/', views.quote_site_survey_detail, name='quote_site_surveys.detail'),
    path('quote-site-surveys-entrada', views.quote_site_surveys_entrada_list, name='quote_site_surveys_entrada.list.no_slash'),
    path('quote-site-surveys-entrada/', views.quote_site_surveys_entrada_list, name='quote_site_surveys_entrada.list'),
    path('quote-site-surveys-entrada/<int:pk>', views.quote_site_survey_entrada_detail, name='quote_site_surveys_entrada.detail.no_slash'),
    path('quote-site-surveys-entrada/<int:pk>/', views.quote_site_survey_entrada_detail, name='quote_site_surveys_entrada.detail'),
    path('reportes/', views.reports_list, name='reports.list'),
    path('reportes/<int:pk>/', views.report_detail, name='reports.detail'),
    path('servicios-pendientes', views.pending_services_list, name='pending_services.list.no_slash'),
    path('servicios-pendientes/', views.pending_services_list, name='pending_services.list'),
    path('parque/pendientes', views.parque_pending_list, name='parque_pending.list.no_slash'),
    path('parque/pendientes/', views.parque_pending_list, name='parque_pending.list'),
    path('search/', views.search, name='search'),
    path('external/locations', views.external_locations, name='external.locations.no_slash'),
    path('external/locations/', views.external_locations, name='external.locations'),
]
