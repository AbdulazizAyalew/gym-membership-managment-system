import os


def navigation(request):
    # Views validate identity once; template rendering must never make HTTP calls.
    viewer = getattr(request, "ui_identity", None)
    loopback = "127.0.0.1" if request.get_host().split(":")[0] == "127.0.0.1" else "localhost"
    return {
        "viewer": viewer,
        "ui_accounts": os.getenv("ACCOUNTS_BROWSER_URL", f"http://{loopback}:8000"),
        "ui_registration": os.getenv("REGISTRATION_BROWSER_URL", f"http://{loopback}:8001"),
        "ui_approval": os.getenv("APPROVAL_BROWSER_URL", f"http://{loopback}:8002"),
        "ui_payments": os.getenv("PAYMENTS_BROWSER_URL", f"http://{loopback}:8003"),
    }


def problem(request, code, status):
    from urllib.parse import urlencode
    from django.http import JsonResponse
    from django.shortcuts import redirect, render
    if "text/html" in request.headers.get("Accept", "") and "/api/" not in request.path and "/internal/" not in request.path:
        urls = navigation(request)
        if code == "authentication_required" and request.method == "GET":
            return_url = urls["ui_registration"] + request.get_full_path()
            return redirect(urls["ui_accounts"] + "/login/?" + urlencode({"next": return_url}))
        descriptions = {
            "authentication_required": "Your session has ended. Sign in and try again.",
            "accounts_unavailable": "We could not verify your session because Accounts is temporarily unavailable. Try again shortly.",
            "dependency_unavailable": "A service this page depends on is temporarily unavailable. Try again shortly.",
            "provider_unavailable_retry_later": "The payment provider is temporarily unavailable. Try again shortly.",
            "membership_not_ready": "Your application must be approved before you can pay. Submit your application, then wait for the gym administrator to review it.",
            "not_found": "This item is not available for your account.",
            "admin_required": "This workspace is available to gym administrators.",
            "member_required": "Please sign in with a member account to use this page.",
            "payment_conflict": "This payment could not be completed. Check your membership approval and payment status before trying again.",
            "invalid_transition": "This action is not available for the current membership status. Refresh the admin workspace to see the latest details.",
        }
        message = descriptions.get(code, "We could not complete this request. Please check your details and try again. If a service is unavailable, try again shortly.")
        return render(request, "problem.html", {"message": message, "status": status, "can_retry": status == 503 and request.method == "GET"}, status=status)
    return JsonResponse({"error": code}, status=status)
