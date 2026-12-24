from config.ui import problem
from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_GET
from .accounts_client import current_identity, AccountsUnavailable
from .forms import ApplicationForm
from .models import Application
from .payments_client import plan_options


def identity(request):
    session = request.COOKIES.get("sessionid", "")
    request.ui_identity = current_identity("sessionid=" + session) if session else None
    return request.ui_identity

@require_http_methods(["GET", "POST"])
def apply(request):
    try:
        user = identity(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    if user["role"] != "member":
        return problem(request, "member_required", 403)
    existing = Application.objects.filter(account_id=user["id"]).first()
    if existing:
        return render(request, "registration/submitted.html", {"application": existing})
    form = ApplicationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        application = form.save(commit=False)
        application.account_id = user["id"]
        try:
            application.save()
        except IntegrityError:
            return problem(request, "application_exists", 409)
        return render(request, "registration/submitted.html", {"application": application}, status=201)
    return render(request, "registration/apply.html", {"form": form, "plans": plan_options()}, status=400 if request.method == "POST" else 200)

@require_GET
def applications(request):
    try:
        user = identity(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    if user["role"] != "admin":
        return problem(request, "admin_required", 403)
    return JsonResponse({"applications": list(Application.objects.order_by("submitted_at").values("id", "account_id", "full_name", "phone", "plan", "submitted_at"))})

@require_GET
def application_detail(request, application_id):
    try:
        user = identity(request)
    except AccountsUnavailable:
        return problem(request, "accounts_unavailable", 503)
    if not user:
        return problem(request, "authentication_required", 401)
    if user["role"] != "admin":
        return problem(request, "admin_required", 403)
    application = Application.objects.filter(pk=application_id).values("id", "account_id", "full_name", "plan").first()
    return JsonResponse(application) if application else JsonResponse({"error": "not_found"}, status=404)
