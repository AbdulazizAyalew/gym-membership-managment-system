import os


def navigation(request):
    return {
        "viewer": request.user if request.user.is_authenticated else None,
        "ui_accounts": os.getenv("ACCOUNTS_BROWSER_URL", "http://localhost:8000"),
        "ui_registration": os.getenv("REGISTRATION_BROWSER_URL", "http://localhost:8001"),
        "ui_approval": os.getenv("APPROVAL_BROWSER_URL", "http://localhost:8002"),
        "ui_payments": os.getenv("PAYMENTS_BROWSER_URL", "http://localhost:8003"),
    }
