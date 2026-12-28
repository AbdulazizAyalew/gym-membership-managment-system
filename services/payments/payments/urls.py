from django.urls import path
from . import views
urlpatterns = [
    path("api/v1/reports/fees/", views.fee_summary, name="fee-summary"),
    path("api/v1/plans/", views.plans, name="plans"),
    path("internal/v1/verified/", views.verified_list, name="verified-list"),
    path("", views.home, name="payments-home"),
    path("orders/", views.create, name="payment-create"),
    path("orders/<uuid:payment_id>/", views.detail, name="payment-detail"),
    path("orders/<uuid:payment_id>/start/", views.start, name="payment-start"),
    path("orders/<uuid:payment_id>/verify/", views.verify, name="payment-verify"),
    path("orders/<uuid:payment_id>/mock-complete/", views.mock_complete, name="mock-complete"),
    path("internal/v1/verified/<uuid:payment_id>/", views.verified, name="verified-payment"),
]
