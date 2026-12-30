from django.urls import path
from . import views, modules

app_name = 'mobile_api'
urlpatterns = [
    path('health/', views.health, name='health'),
    path('auth/login/', views.login, name='login'),
    path('auth/refresh/', views.refresh, name='refresh'),
    path('auth/logout/', views.logout, name='logout'),
    path('auth/profile/', views.profile, name='profile'),
    path('reportes/', views.reports, name='reports'),
    path('reportes/<int:pk>/', views.report_detail, name='report_detail'),
]

urlpatterns += [path('modules/', modules.modules, name='modules'), path('modules/<str:key>/', modules.module_rows, name='module_rows'), path('reportes/<int:pk>/note/', modules.save_note, name='save_note')]

from . import service_forms
urlpatterns += [path('reportes/<int:pk>/form/',service_forms.form,name="service_form"),path('reportes/<int:pk>/start/',service_forms.start,name="service_start"),path('reportes/<int:pk>/form/save/',service_forms.save,name="service_save"),path('reportes/<int:pk>/live-autosave/',service_forms.live_autosave,name="service_live_autosave")]
from . import tracking
urlpatterns += [path('reportes/<int:pk>/tracking/',tracking.track,name='tracking')]
from . import evidence
urlpatterns += [path('reportes/<int:pk>/evidence/',evidence.upload,name='evidence_upload')]
from . import closing
urlpatterns += [path('reportes/<int:pk>/close/',closing.close_visit,name='service_close')]

from . import operations09, admin11, project12
urlpatterns += [
    path('operations/<str:module>/<int:pk>/', project12.menu, name='operations09_menu'),
    path('operations/<str:module>/<int:pk>/execute/', project12.execute, name='operations09_execute'),
    path('reportes/<int:pk>/monitor/', operations09.report_monitor, name='operations09_monitor'),
    path('reportes/<int:pk>/fotos/<int:photo>/', operations09.report_photo, name='operations09_report_photo'),
    path('monitoreo/', operations09.live_monitor_list, name='operations09_monitor_list'),
]

from . import documents09
urlpatterns += [
    path('levantamientos/<int:pk>/cotizacion/',documents09.upload_quote,name='quote_upload09'),
    path('cotizaciones/<int:pk>/archivo/',documents09.download_quote,name='quote_download09'),
    path('reportes/<int:pk>/visitas/<int:visit>/documento/',documents09.visit_document,name='visit_document09'),
    path('reportes/<int:pk>/visitas/<int:visit>/imagen/<int:photo>/',documents09.visit_image,name='visit_image09'),
]

from . import start10
urlpatterns += [path('reportes/<int:pk>/start-offline/',start10.start_offline,name='service_start_offline')]

from . import technician10
urlpatterns += [
    path('tecnico/levantamientos/',technician10.create_survey,name='tech_create_survey10'),
    path('tecnico/levantamientos/<int:pk>/',technician10.survey_detail,name='tech_survey10'),
    path('tecnico/levantamientos/<int:pk>/materiales/',technician10.material_sheet,name='tech_material10'),
    path('tecnico/reportes/<int:pk>/visitas/<int:visit>/word/',technician10.visit_word,name='tech_visit_word10'),
    path('tecnico/fotograficos/<int:pk>/word/',technician10.photo_word,name='tech_photo_word10'),
]

urlpatterns += [
    path('admin/reportes/<int:pk>/gastos/parque/importar/', admin11.parque_import, name='parque_import'),
    path('admin/reportes/<int:pk>/gastos/parque/', admin11.parque_preview, name='parque_preview'),
    path('admin/reportes/<int:pk>/gastos/', admin11.expenses, name='admin11_expenses'),
    path('admin/documentos/<str:module>/<int:pk>/<int:visit>/word/', project12.word, name='admin11_word'),
    path('admin/usuarios/<int:pk>/foto/', admin11.user_photo, name='admin11_user_photo'),
]

urlpatterns += [
    path('proyectistas/levantamientos/<int:pk>/archivos/', project12.attachments, name='project12_attachments'),
    path('proyectistas/levantamientos/<int:pk>/archivos/subir/', project12.upload, name='project12_upload'),
    path('proyectistas/levantamientos/<int:pk>/archivos/<str:kind>/<int:attachment>/', project12.download, name='project12_download'),
    path('memorias/<int:pk>/foto/', project12.memory_photo, name='project12_memory_photo'),
    path('memorias/<int:pk>/ia/', project12.memory_ai, name='project12_memory_ai'),
]

from . import survey121
urlpatterns += [path('proyectistas/levantamientos/<int:pk>/ia/', survey121.assistance, name='survey121_ai')]

from . import notifications as mobile_notifications
urlpatterns += [
    path('notifications/', mobile_notifications.notifications_list, name='notifications_list'),
    path('notifications/unread-count/', mobile_notifications.unread_count, name='notifications_unread_count'),
    path('notifications/<int:pk>/read/', mobile_notifications.mark_read, name='notifications_mark_read'),
    path('notifications/read-all/', mobile_notifications.mark_all_read, name='notifications_mark_all_read'),
]

from .client_history import suggestions
urlpatterns += [path('clientes/sugerencias/', suggestions, name='client_suggestions')]

from . import audio as mobile_audio
urlpatterns += [
    path('ia/transcribir/', mobile_audio.transcribe_audio, name='mobile_ai_transcribe'),
    path('ia/refinar/', mobile_audio.refine_text, name='mobile_ai_refine'),
]

from . import survey_live
urlpatterns += [
    path('levantamientos/<int:pk>/start/', survey_live.start, name='survey_live_start'),
    path('levantamientos/<int:pk>/checkpoint/', survey_live.checkpoint, name='survey_live_checkpoint'),
    path('levantamientos/<int:pk>/stop/', survey_live.stop, name='survey_live_stop'),
    path('levantamientos/<int:pk>/tracking/', survey_live.track, name='survey_live_track'),
    path('levantamientos/<int:pk>/live-autosave/', survey_live.autosave, name='survey_live_autosave'),
    path('levantamientos/<int:pk>/live-photo/', survey_live.live_photo, name='survey_live_photo'),
    path('levantamientos/<int:pk>/monitor/', survey_live.monitor, name='survey_live_monitor'),
]

from . import updates
urlpatterns += [
    path('updates/', updates.latest, name='updates'),
    path('updates/<int:code>/apk/', updates.download, name='update_download'),
]

from . import warehouse
urlpatterns += [
    path('warehouse/', warehouse.warehouse_list, name='warehouse_list'),
    path('warehouse/<int:pk>/upload/', warehouse.warehouse_upload, name='warehouse_upload'),
    path('warehouse/<int:pk>/file/', warehouse.warehouse_file, name='warehouse_file'),
]

from . import material_flow
urlpatterns += [
    path('warehouse/<int:pk>/history/', material_flow.mobile_history, name='material_history'),
    path('warehouse/<int:pk>/record/', material_flow.mobile_record, name='material_record'),
]
