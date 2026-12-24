import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen

class DependencyUnavailable(Exception):
    pass

def read_json(url, headers):
    try:
        with urlopen(Request(url, headers=headers), timeout=5) as response:
            return json.load(response)
    except (URLError, ValueError, TimeoutError) as exc:
        raise DependencyUnavailable() from exc

def application_details(application_id, cookie):
    base = os.getenv("REGISTRATION_URL", "http://registration:8000")
    return read_json(f"{base}/registration/api/v1/applications/{application_id}/", {"Cookie": cookie})

def verified_payment(payment_id):
    # Payments is not implemented yet: missing configuration fails closed.
    base = os.getenv("PAYMENTS_URL")
    key = os.getenv("PAYMENTS_SERVICE_KEY")
    if not base or not key:
        raise DependencyUnavailable()
    return read_json(f"{base}/payments/internal/v1/verified/{payment_id}/", {"X-Service-Key": key})
