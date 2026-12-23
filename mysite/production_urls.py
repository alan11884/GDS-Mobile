from django.http import HttpResponse
from django.urls import path
from .urls import urlpatterns as application_urls


def media_access(request):
    # Only Nginx can reach this route. Private materials and APKs never use /media/.
    return HttpResponse(status=204 if request.user.is_authenticated else 403)


urlpatterns = [path('_media_access', media_access), *application_urls]
