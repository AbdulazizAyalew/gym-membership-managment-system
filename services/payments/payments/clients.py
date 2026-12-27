import json
import os
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

class ApprovalUnavailable(Exception):
    pass

def own_membership(session):
    url = os.getenv("APPROVAL_URL", "http://approval:8000") + "/approval/api/v1/me/"
    try:
        with urlopen(Request(url, headers={"Cookie": "sessionid=" + session}), timeout=2) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise ApprovalUnavailable() from exc
    except (URLError, ValueError, TimeoutError) as exc:
        raise ApprovalUnavailable() from exc
