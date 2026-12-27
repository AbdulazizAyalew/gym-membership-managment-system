import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

class AccountsUnavailable(Exception):
    pass

def current_identity(cookie):
    # Only forward the session cookie to a configured, trusted accounts origin.
    request = Request(os.getenv("ACCOUNTS_URL", "http://accounts:8000") + "/api/v1/auth/me/", headers={"Cookie": cookie})
    try:
        with urlopen(request, timeout=2) as response:
            identity = json.load(response)
            if identity.get("role") not in ("admin", "member"):
                raise AccountsUnavailable()
            return identity
    except HTTPError as exc:
        if exc.code == 401:
            return None
        raise AccountsUnavailable() from exc
    except (URLError, TimeoutError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AccountsUnavailable() from exc
