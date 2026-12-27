from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.views.decorators.http import require_GET

from ..models import User


@login_required
@require_GET
def notifications(request):
    if request.user.role not in (User.Role.MEMBER, User.Role.ADMIN):
        raise PermissionDenied
    return render(request, "workspace/notifications.html", {
        "component": "notifications",
        "page_title": "Notifications",
        "is_admin": request.user.role == User.Role.ADMIN,
    })
