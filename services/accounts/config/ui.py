import os

from django.db import DatabaseError

from accounts.models import ADMIN_INBOX_KINDS


def browser_urls(request):
    loopback = "127.0.0.1" if request.get_host().split(":")[0] == "127.0.0.1" else "localhost"
    return {
        "ui_accounts": os.getenv("ACCOUNTS_BROWSER_URL", f"http://{loopback}:8000"),
        "ui_registration": os.getenv("REGISTRATION_BROWSER_URL", f"http://{loopback}:8001"),
        "ui_approval": os.getenv("APPROVAL_BROWSER_URL", f"http://{loopback}:8002"),
        "ui_payments": os.getenv("PAYMENTS_BROWSER_URL", f"http://{loopback}:8003"),
    }


def notification_unread_count(user):
    if not user.is_authenticated or user.role not in ("admin", "member"):
        return 0
    try:
        unread = user.notifications.filter(recipient_role=user.role, read_at__isnull=True)
        if user.role == "admin":
            unread = unread.filter(kind__in=ADMIN_INBOX_KINDS)
        return unread.count()
    except DatabaseError:
        return 0


def navigation(request):
    return {
        **browser_urls(request),
        "notification_unread_count": notification_unread_count(request.user),
        "viewer": request.user if request.user.is_authenticated else None,
    }
