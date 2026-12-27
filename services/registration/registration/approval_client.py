"""Read the current member's review outcome from Approval."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ReviewUnavailable(Exception):
    pass


def own_review(cookie, application_id):
    base = os.getenv("APPROVAL_URL", "http://approval:8000").rstrip("/")
    request = Request(f"{base}/approval/api/v1/me/", headers={"Cookie": cookie})
    try:
        with urlopen(request, timeout=2) as response:
            review = json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise ReviewUnavailable() from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise ReviewUnavailable() from exc
    if not isinstance(review, dict) or review.get("application_id") != str(application_id):
        raise ReviewUnavailable()
    if review.get("status") not in ("awaiting_payment", "rejected", "active", "suspended", "exited"):
        raise ReviewUnavailable()
    return review
