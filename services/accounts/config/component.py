"""Allow each packaged Django process to execute only its owned routes."""
from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import redirect

from .ui import browser_urls


WORKSPACES = {
    "/workspace/attendance": "attendance",
    "/workspace/reports": "reports",
    "/workspace/issues": "issues",
    "/workspace/equipment": "issues",
}


class ComponentBoundaryMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info == "/healthz":
            return HttpResponse("ok", content_type="text/plain")
        if (
            settings.FITPASS_COMPONENT in WORKSPACES.values()
            and request.path_info == "/login/"
            and request.method in ("GET", "HEAD")
        ):
            return redirect(browser_urls(request)["ui_accounts"] + request.get_full_path())
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        path = request.path_info
        if path.startswith("/__reload__/"):
            return None
        owner = next((
            component for prefix, component in WORKSPACES.items()
            if path == prefix or path.startswith(prefix + "/")
        ), "accounts")
        if settings.FITPASS_COMPONENT not in ("all", owner):
            raise Http404
        return None
