from django.urls import include, path
urlpatterns = [path("approval/", include("approval.urls"))]
