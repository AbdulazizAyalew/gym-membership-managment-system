import os


def navigation(request):
    # Views validate identity once; template rendering must never make HTTP calls.
    viewer = getattr(request, "ui_identity", None)
    return {
        "viewer": viewer,
        "ui_accounts": os.getenv("ACCOUNTS_BROWSER_URL", "http://localhost:8000"),
        "ui_registration": os.getenv("REGISTRATION_BROWSER_URL", "http://localhost:8001"),
        "ui_approval": os.getenv("APPROVAL_BROWSER_URL", "http://localhost:8002"),
        "ui_payments": os.getenv("PAYMENTS_BROWSER_URL", "http://localhost:8003"),
    }


def problem(request, code, status):
    from django.http import JsonResponse
    from django.shortcuts import render
    if "text/html" in request.headers.get("Accept", "") and "/api/" not in request.path and "/internal/" not in request.path:
        descriptions = {
            "authentication_required": "Please sign in to continue.",
            "membership_not_ready": "Your application must be approved before you can pay. Submit your application, then wait for the gym administrator to review it.",
            "not_found": "This item is not available for your account. If you just submitted an application, your admin may still be reviewing it.",
            "admin_required": "This workspace is available to gym administrators.",
            "member_required": "Please sign in with a member account to use this page.",
            "payment_conflict": "This payment could not be completed. Check your membership approval and payment status before trying again.",
            "invalid_transition": "This action is not available for the current membership status. Refresh the admin workspace to see the latest details.",
        }
        message = descriptions.get(code, "We could not complete this request. Please check your details and try again. If a service is unavailable, try again shortly.")
        return render(request, "problem.html", {"message": message, "status": status}, status=status)
    return JsonResponse({"error": code}, status=status)
