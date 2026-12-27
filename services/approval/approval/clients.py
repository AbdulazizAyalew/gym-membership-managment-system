import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

class DependencyUnavailable(Exception):
    pass

def read_json(url, headers):
    try:
        with urlopen(Request(url, headers=headers), timeout=2) as response:
            return json.load(response)
    except (URLError, ValueError, TimeoutError) as exc:
        raise DependencyUnavailable() from exc

def application_details(application_id, cookie):
    base = os.getenv("REGISTRATION_URL", "http://registration:8000")
    return read_json(f"{base}/registration/api/v1/applications/{application_id}/", {"Cookie": cookie})

def verified_payment(payment_id):
    # Missing payment configuration fails closed.
    base = os.getenv("PAYMENTS_URL")
    key = os.getenv("PAYMENTS_SERVICE_KEY")
    if not base or not key:
        raise DependencyUnavailable()
    return read_json(f"{base}/payments/internal/v1/verified/{payment_id}/", {"X-Service-Key": key})


def application_list(cookie):
    base = os.getenv("REGISTRATION_URL", "http://registration:8000")
    return read_json(f"{base}/registration/api/v1/applications/", {"Cookie": cookie})["applications"]

def verified_payments(account_id):
    base = os.getenv("PAYMENTS_URL")
    key = os.getenv("PAYMENTS_SERVICE_KEY")
    if not base or not key:
        raise DependencyUnavailable()
    result = read_json(f"{base}/payments/internal/v1/verified/?account_id={account_id}", {"X-Service-Key": key})
    payments = result.get("payments") if isinstance(result, dict) else None
    if not isinstance(payments, list) or any(
        not isinstance(payment, dict) or not {"id", "application_id", "purpose"} <= payment.keys()
        for payment in payments
    ):
        raise DependencyUnavailable()
    return payments


def own_application(cookie):
    base = os.getenv("REGISTRATION_URL", "http://registration:8000").rstrip("/")
    try:
        application = read_json(f"{base}/registration/api/v1/me/", {"Cookie": cookie})
    except DependencyUnavailable as exc:
        cause = exc.__cause__
        if isinstance(cause, HTTPError) and cause.code == 404:
            return None
        raise
    if not isinstance(application, dict) or not {"id", "plan", "submitted_at"} <= application.keys():
        raise DependencyUnavailable()
    return application
