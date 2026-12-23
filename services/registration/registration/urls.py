from django.urls import path
from . import views
urlpatterns = [path("apply/", views.apply, name="apply"), path("api/v1/applications/", views.applications, name="applications")]
