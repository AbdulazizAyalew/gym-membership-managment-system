import os
import secrets
from uuid import UUID

from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import Application


@csrf_exempt  # Machine requests only. Browser sessions grant no access.
@require_POST
@never_cache
def notification_events(request):
    key = os.getenv("NOTIFICATIONS_SERVICE_KEY", "")
    supplied = request.headers.get("X-Service-Key", "")
    if not key or not secrets.compare_digest(key.encode(), supplied.encode()):
        return JsonResponse({"error": "forbidden"}, status=403)

    action = request.POST.get("action")
    if action == "ack":
        try:
            ids = [UUID(value) for value in request.POST.getlist("id")]
        except ValueError:
            return JsonResponse({"error": "invalid_id"}, status=400)
        Application.objects.filter(pk__in=ids, notification_acked_at=None).update(
            notification_acked_at=timezone.now()
        )
        return JsonResponse({"ok": True})
    if action != "poll":
        return JsonResponse({"error": "invalid_action"}, status=400)

    pending = Application.objects.filter(notification_acked_at=None).order_by("submitted_at", "pk")
    return JsonResponse({"events": [
        {
            "id": application.pk,
            "kind": "application_submitted",
            "application_id": application.pk,
            "account_id": application.account_id,
            "full_name": application.full_name,
            "plan": application.plan,
            "created_at": application.submitted_at,
        }
        for application in pending[:100]
    ]})
