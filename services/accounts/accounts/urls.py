from django.urls import path
from django.views.generic import RedirectView

from . import views
from .workspace import attendance, fee_reports, issues, notifications, reports

urlpatterns = [
    path("workspace/notifications/", notifications.notifications, name="notifications"),
    path("workspace/notifications/read-all/", notifications.mark_read, name="notifications-read-all"),
    path("workspace/notifications/<int:pk>/", notifications.notification_detail, name="notification-detail"),
    path("workspace/notifications/<int:pk>/read/", notifications.mark_read, name="notification-read"),
    path("workspace/attendance/", attendance.attendance, name="attendance"),
    path("workspace/attendance/checkout/<int:visit_id>/", attendance.check_out, name="attendance-checkout"),
    path("workspace/attendance/visits/<int:visit_id>/checkout/", attendance.admin_check_out, name="attendance-admin-checkout"),
    path("workspace/attendance/occupancy/", attendance.occupancy, name="attendance-occupancy"),
    path("workspace/reports/fees/", fee_reports.fees, name="fee-report"),
    path("workspace/reports/fees/export.pdf", fee_reports.fees, {"export": True}, name="fee-report-export"),
    path("workspace/reports/", reports.reports, name="reports"),
    path("workspace/reports/export.pdf", reports.export_pdf, name="reports-export-pdf"),
    path("workspace/issues/", issues.issues, name="issues"),
    path("workspace/issues/<int:issue_id>/status/", issues.update_issue, name="issue-status"),
    path("workspace/equipment/", RedirectView.as_view(pattern_name="issues"), name="equipment"),
    path("profile/", views.profile, name="profile"),
    path("signup/", views.signup, name="signup"),
    path("", views.home, name="home"),
    path("login/", views.AccountLoginView.as_view(), name="login"),
    path("sign-out/", views.confirm_sign_out, name="confirm-sign-out"),
    path("logout/", views.AccountLogoutView.as_view(), name="logout"),
    path("api/v1/auth/me/", views.session_user, name="session-user"),
    path("internal/v1/members/", views.create_member, name="create-member"),
    path("internal/v1/users/<uuid:user_id>/", views.member_identity, name="member-identity"),
]
