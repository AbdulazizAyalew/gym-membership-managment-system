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


def membership_list(session):
    if not session:
        raise ApprovalUnavailable()
    base = os.getenv("APPROVAL_URL", "http://approval:8000").rstrip("/")
    headers = {"Cookie": f"sessionid={session}"}
    try:
        with urlopen(Request(base + "/approval/api/v1/memberships/", headers=headers), timeout=2) as response:
            data = json.load(response)
            records = data.get("memberships") if isinstance(data, dict) else None
            if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
                raise ApprovalUnavailable()
            return records
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise ApprovalUnavailable() from exc
