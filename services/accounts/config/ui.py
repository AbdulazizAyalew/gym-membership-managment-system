import os


def browser_urls(request):
    loopback = "127.0.0.1" if request.get_host().split(":")[0] == "127.0.0.1" else "localhost"
    return {
        "ui_accounts": os.getenv("ACCOUNTS_BROWSER_URL", f"http://{loopback}:8000"),
        "ui_registration": os.getenv("REGISTRATION_BROWSER_URL", f"http://{loopback}:8001"),
        "ui_approval": os.getenv("APPROVAL_BROWSER_URL", f"http://{loopback}:8002"),
        "ui_payments": os.getenv("PAYMENTS_BROWSER_URL", f"http://{loopback}:8003"),
    }


def navigation(request):
    return {
        **browser_urls(request),
        "viewer": request.user if request.user.is_authenticated else None,
    }
