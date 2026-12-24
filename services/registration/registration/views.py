from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods, require_GET
from .accounts_client import current_identity, AccountsUnavailable
from .forms import ApplicationForm
from .models import Application


def identity(request):
    session = request.COOKIES.get("sessionid", "")
    return current_identity("sessionid=" + session) if session else None

@require_http_methods(["GET", "POST"])
def apply(request):
    try:
        user = identity(request)
    except AccountsUnavailable:
        return JsonResponse({"error": "accounts_unavailable"}, status=503)
    if not user:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if user["role"] != "member":
        return JsonResponse({"error": "member_required"}, status=403)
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
            return JsonResponse({"error": "application_exists"}, status=409)
        return render(request, "registration/submitted.html", {"application": application}, status=201)
    return render(request, "registration/apply.html", {"form": form}, status=400 if request.method == "POST" else 200)

@require_GET
def applications(request):
    try:
        user = identity(request)
    except AccountsUnavailable:
        return JsonResponse({"error": "accounts_unavailable"}, status=503)
    if not user:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if user["role"] != "admin":
        return JsonResponse({"error": "admin_required"}, status=403)
    return JsonResponse({"applications": list(Application.objects.order_by("submitted_at").values("id", "account_id", "full_name", "phone", "plan", "submitted_at"))})

@require_GET
def application_detail(request, application_id):
    try:
        user = identity(request)
    except AccountsUnavailable:
        return JsonResponse({"error": "accounts_unavailable"}, status=503)
    if not user:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if user["role"] != "admin":
        return JsonResponse({"error": "admin_required"}, status=403)
    application = Application.objects.filter(pk=application_id).values("id", "account_id", "full_name", "plan").first()
    return JsonResponse(application) if application else JsonResponse({"error": "not_found"}, status=404)
