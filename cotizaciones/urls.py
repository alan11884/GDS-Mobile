from django.urls import path
from . import views

urlpatterns = [
    path('cotizaciones/',                                    views.index,               name='cotizaciones.index'),
    path('cotizaciones/create/',                             views.create,              name='cotizaciones.create'),
    path('cotizaciones/store/',                              views.store,               name='cotizaciones.store'),
    path('cotizaciones/site-survey/<int:pk>/asignar/',       views.assign,              name='cotizaciones.assign'),
    path('cotizaciones/<int:pk>/',                           views.show,                name='cotizaciones.show'),
    path('cotizaciones/<int:pk>/archivo/',                   views.archivo,             name='cotizaciones.archivo'),
    path('cotizaciones/<int:pk>/delete/',                    views.destroy,             name='cotizaciones.destroy'),
    path('cotizaciones/<int:pk>/validar-proyectista/',       views.validar_proyectista, name='cotizaciones.validarProyectista'),
    path('cotizaciones/<int:pk>/rechazar-proyectista/',      views.rechazar_proyectista, name='cotizaciones.rechazarProyectista'),
    path('cotizaciones/<int:pk>/validar-admin/',             views.validar_admin,       name='cotizaciones.validarAdmin'),
    path('cotizaciones/<int:pk>/rechazar-admin/',            views.rechazar_admin,      name='cotizaciones.rechazarAdmin'),
]
