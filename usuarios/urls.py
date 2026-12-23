from django.urls import path
from . import views

urlpatterns = [
    path('usuarios/',                views.index,   name='usuarios.index'),
    path('usuarios/create/',         views.create,  name='usuarios.create'),
    path('usuarios/store/',          views.store,   name='usuarios.store'),
    path('usuarios/<int:pk>/edit/',  views.edit,    name='usuarios.edit'),
    path('usuarios/<int:pk>/update/', views.update, name='usuarios.update'),
    path('usuarios/<int:pk>/delete/', views.destroy, name='usuarios.destroy'),
    path('api/personnel/',           views.get_personnel_api, name='api.personnel'),
]

from mobile_api.admin import manage_updates
urlpatterns += [path('actualizaciones/', manage_updates, name='manage_updates')]
