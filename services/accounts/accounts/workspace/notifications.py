import logging

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from ..models import User


logger = logging.getLogger(__name__)


def inbox(user):
    if user.role not in (User.Role.MEMBER, User.Role.ADMIN):
        raise PermissionDenied
    return user.notifications.filter(recipient_role=user.role)


def render_inbox(request, **context):
    return render(request, "workspace/notifications.html", {
        "component": "notifications",
        "page_title": "Notifications",
        "is_admin": request.user.role == User.Role.ADMIN,
        **context,
    }, status=503 if context.get("unavailable") else 200)


@login_required
@never_cache
@require_GET
def notifications(request):
    try:
        items = inbox(request.user)
        page = Paginator(items, 20).get_page(request.GET.get("page"))
        return render_inbox(request, page=page, unread=items.filter(read_at=None).count())
    except DatabaseError:
        logger.exception("Could not load notifications")
        return render_inbox(request, unavailable=True)


@login_required
@never_cache
@require_POST
def mark_read(request, pk=None):
    try:
        items = inbox(request.user)
        if pk is not None:
            items = items.filter(pk=pk)
            if not items.exists():
                raise Http404
        items.filter(read_at=None).update(read_at=timezone.now())
    except DatabaseError:
        logger.exception("Could not mark notifications as read")
        return render_inbox(request, unavailable=True)
    page = request.POST.get("page", "")
    if page.isdecimal() and len(page) <= 9:
        return redirect(reverse("notifications", query={"page": page}))
    return redirect("notifications")
