from django.urls import path
from . import views
from .notifications import notification_events
urlpatterns = [
    path("internal/v1/notifications/", notification_events),
    path("api/v1/check-in/", views.check_in_membership, name="check-in-membership"),
    path("api/v1/memberships/", views.memberships, name="memberships"),
    path("api/v1/me/", views.own_membership, name="own-membership"),
    path("applications/review/", views.review, name="review-form"),
    path("", views.dashboard, name="dashboard"),
    path("card/qr.svg", views.qr_image, name="qr-image"),
    path("applications/<uuid:application_id>/review/", views.review, name="review"),
    path("memberships/<uuid:membership_id>/actions/", views.action, name="action"),
    path("card/", views.card, name="card"),
]
