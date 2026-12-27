import json
import os
from urllib.error import URLError
from urllib.request import urlopen


def plan_options():
    """Read the payment component's public fee contract; never invent fallback prices."""
    url = os.getenv("PAYMENTS_URL", "http://payments:8000") + "/payments/api/v1/plans/"
    try:
        with urlopen(url, timeout=2) as response:
            plans = json.load(response)["plans"]
        if not isinstance(plans, list):
            return []
        return plans
    except (URLError, TimeoutError, ValueError, KeyError, TypeError):
        return []
