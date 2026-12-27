from django.urls import path

from . import views

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("", views.home, name="home"),
    path("login/", views.AccountLoginView.as_view(), name="login"),
    path("logout/", views.AccountLogoutView.as_view(), name="logout"),
    path("api/v1/auth/me/", views.session_user, name="session-user"),
    path("internal/v1/members/", views.create_member, name="create-member"),
    path("internal/v1/users/<uuid:user_id>/", views.member_identity, name="member-identity"),
]
