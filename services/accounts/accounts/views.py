import json
import os
import secrets
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.contrib.auth.views import LoginView, LogoutView

from config.ui import notification_unread_count, browser_urls

from .forms import EmailLoginForm, MemberSignupForm


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailLoginForm
    redirect_authenticated_user = True
    next_page = reverse_lazy("home")

    def get_success_url_allowed_hosts(self):
        hosts = super().get_success_url_allowed_hosts()
        for name, port in (("REGISTRATION", 8001), ("APPROVAL", 8002), ("PAYMENTS", 8003)):
            configured = os.getenv(f"{name}_BROWSER_URL")
            if configured:
                hosts.add(urlsplit(configured).netloc)
            else:
                hosts.update({f"localhost:{port}", f"127.0.0.1:{port}"})
        return hosts


class AccountLogoutView(LogoutView):
    next_page = reverse_lazy("login")


@require_GET
@never_cache
def confirm_sign_out(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return render(request, "accounts/sign_out.html")


@login_required
def home(request):
    return render(request, "accounts/home.html", {"role": request.user.role})


@login_required
@require_GET
def profile(request):
    return render(request, "accounts/profile.html")


@require_GET
@never_cache
def session_user(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    identity = {"id": str(request.user.pk), "email": request.user.email, "role": request.user.role}
    identity["notification_unread_count"] = notification_unread_count(request.user)
    return JsonResponse(identity)


def has_service_key(request):
    expected = os.getenv("ACCOUNTS_SERVICE_KEY", "")
    supplied = request.headers.get("X-Service-Key", "")
    return bool(expected and supplied and secrets.compare_digest(expected, supplied))


@csrf_exempt  # Service-to-service calls authenticate with X-Service-Key, not a browser CSRF cookie.
@require_POST
def create_member(request):
    """Registration's required interface. Only the private service network may expose this URL."""
    if not has_service_key(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "invalid_json"}, status=400)
    if not isinstance(data, dict) or not isinstance(data.get("email"), str) or not isinstance(data.get("password"), str):
        return JsonResponse({"error": "invalid_input"}, status=400)
    email = data["email"].strip().lower()
    if not email or len(email) > 254 or "@" not in email:
        return JsonResponse({"error": "invalid_email"}, status=400)
    if any(not isinstance(data.get(k, ""), str) for k in ("first_name", "last_name")):
        return JsonResponse({"error": "invalid_input"}, status=400)
    if get_user_model().objects.filter(email=email).exists():
        return JsonResponse({"error": "email_exists"}, status=409)
    user = get_user_model()(email=email, first_name=data.get("first_name", "").strip(), last_name=data.get("last_name", "").strip())
    try:
        user.full_clean(exclude=("password",), validate_unique=False)
        validate_password(data["password"], user=user)
        user.set_password(data["password"])
        user.save()
    except ValidationError as exc:
        return JsonResponse({"error": "invalid_input", "details": exc.message_dict if hasattr(exc, "message_dict") else exc.messages}, status=400)
    except IntegrityError:
        return JsonResponse({"error": "email_exists"}, status=409)
    return JsonResponse({"id": str(user.pk), "email": user.email, "role": user.role}, status=201)


@require_GET
def member_identity(request, user_id):
    if not has_service_key(request):
        return JsonResponse({"error": "forbidden"}, status=403)
    try:
        user = get_user_model().objects.get(pk=user_id)
    except get_user_model().DoesNotExist:
        return JsonResponse({"error": "not_found"}, status=404)
    return JsonResponse({"id": str(user.pk), "email": user.email, "role": user.role, "is_active": user.is_active})


@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = MemberSignupForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            user = form.save(commit=False)
            user.role = "member"
            user.is_staff = False
            user.is_superuser = False
            user.save()
        except IntegrityError:
            form.add_error("email", "An account with this email already exists.")
        else:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            registration_url = browser_urls(request)["ui_registration"].rstrip("/")
            return redirect(f"{registration_url}/registration/apply/")
    return render(request, "accounts/signup.html", {"form": form}, status=400 if request.method == "POST" else 200)
