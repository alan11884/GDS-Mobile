from django.urls import path
from . import views

urlpatterns = [
    path('site-survey/',                                  views.index,             name='site_survey.index'),
    path('site-survey/create/',                           views.create,            name='site_survey.create'),
    path('site-survey/store/',                            views.store,             name='site_survey.store'),
    path('site-survey/<int:pk>/seguimiento/',             views.seguimiento,       name='site_survey.seguimiento'),
    path('site-survey/<int:pk>/edit/',                    views.edit,              name='site_survey.edit'),
    path('site-survey/<int:pk>/monitor/',                 views.live_monitor,      name='site_survey.live_monitor'),
    path('site-survey/<int:pk>/live-feed/',               views.live_feed,         name='site_survey.live_feed'),
    path('site-survey/<int:pk>/live-autosave/',           views.live_autosave,     name='site_survey.live_autosave'),
    path('site-survey/<int:pk>/live-stop/',               views.live_stop,         name='site_survey.live_stop'),
    path('site-survey/<int:pk>/update/',                  views.update,            name='site_survey.update'),
    path('site-survey/<int:pk>/materiales-hoja/',         views.upload_material_sheet, name='site_survey.uploadMaterialSheet'),
    path('site-survey/<int:pk>/crear-opcion/',            views.create_variant,    name='site_survey.createVariant'),
    path('site-survey/<int:pk>/delete/',                  views.destroy,           name='site_survey.destroy'),
    path('site-survey/<int:pk>/export/pdf/',              views.export_pdf,        name='site_survey.export.pdf'),
    path('site-survey/<int:pk>/export/word/',             views.export_word,       name='site_survey.export.word'),
    path('site-survey/<int:pk>/export/json/',             views.export_json,       name='site_survey.export.json'),
    path('api/site-survey/<int:pk>/',                     views.show_api,          name='api.site_survey.json'),
    path('api/site-survey/knowledge/',                    views.knowledge_suggestions, name='api.site_survey.knowledge'),
    path('api/site-survey/clientes/',                     views.client_suggestions, name='api.site_survey.clientes'),
    path('api/site-survey/guias/',                        views.technical_guides,  name='api.site_survey.guias'),

    # Workflow actions
    path('site-survey/<int:pk>/enviar-revision/',         views.enviar_revision,   name='site_survey.enviarRevision'),
    path('site-survey/<int:pk>/enviar-revision-soporte/', views.enviar_revision_soporte, name='site_survey.enviarRevisionSoporte'),
    path('site-survey/<int:pk>/validar-materiales/',      views.validar_materiales_soporte, name='site_survey.validarMaterialesSoporte'),
    path('site-survey/<int:pk>/solicitar-cambios-materiales/', views.solicitar_cambios_materiales_soporte, name='site_survey.solicitarCambiosMaterialesSoporte'),
    path('site-survey/<int:pk>/validar/',                 views.validar,           name='site_survey.validar'),
    path('site-survey/<int:pk>/rechazar/',                views.rechazar,          name='site_survey.rechazar'),
    path('site-survey/<int:pk>/marcar-apto/',             views.marcar_apto,       name='site_survey.marcarApto'),
    path('site-survey/<int:pk>/forzar-estado/',           views.forzar_estado_admin, name='site_survey.forzarEstadoAdmin'),
]
