"""Read membership eligibility from Approval using the current session."""
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ApprovalUnavailable(Exception):
    pass


def membership_data(session, code=None):
    base = os.getenv("APPROVAL_URL", "http://approval:8000").rstrip("/")
    headers = {"Cookie": f"sessionid={session}"}
    path = "/approval/api/v1/me/"
    if code is not None:
        path = "/approval/api/v1/check-in/"
        headers["X-Membership-Code"] = str(code)
    try:
        with urlopen(Request(base + path, headers=headers), timeout=2) as response:
            data = json.load(response)
            if not isinstance(data, dict):
                raise ApprovalUnavailable()
            return data
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise ApprovalUnavailable() from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise ApprovalUnavailable() from exc
