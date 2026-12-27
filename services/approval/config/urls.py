from django.conf import settings
from django.urls import include, path
urlpatterns = [path("approval/", include("approval.urls"))]

if settings.BROWSER_RELOAD:
    urlpatterns += [path("__reload__/", include("django_browser_reload.urls"))]
