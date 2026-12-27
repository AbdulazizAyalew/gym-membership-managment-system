from django.urls import path
from . import views
from .notifications import notification_events

urlpatterns = [
    path("internal/v1/notifications/", notification_events),
    path("api/v1/me/", views.own_application, name="own-application"),
    path("api/v1/applications/<uuid:application_id>/", views.application_detail, name="application-detail"),
    path("apply/", views.apply, name="apply"),
    path("api/v1/applications/", views.applications, name="applications"),
]
