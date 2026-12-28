"""Admin fee report. Payments owns and aggregates the verified orders."""

import json
import os
from decimal import Decimal, InvalidOperation
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..models import User
from .report_pdf import _build_pdf, _text
from .reports import ReportFilters


class FeesUnavailable(Exception):
    pass


class FeeFilters(ReportFilters):
    status = None


def fetch_fees(session_key, query):
    base = os.getenv("PAYMENTS_URL", "http://payments:8000").rstrip("/")
    request = Request(f"{base}/payments/api/v1/reports/fees/?{query}",
                      headers={"Cookie": f"sessionid={session_key}"})
    try:
        with urlopen(request, timeout=3) as response:
            rows = json.load(response)["fees"]
        if not isinstance(rows, list):
            raise ValueError
        for row in rows:
            amount = Decimal(row["total"])
            if not amount.is_finite() or amount < 0 or type(row["count"]) is not int or row["count"] < 1:
                raise ValueError
            row["total"] = f"{amount:.2f}"
            for field in ("plan", "purpose", "provider", "currency"):
                if not isinstance(row[field], str):
                    raise ValueError
        return rows
    except (URLError, TimeoutError, ValueError, TypeError, KeyError, InvalidOperation) as exc:
        raise FeesUnavailable() from exc


@login_required
@require_GET
@never_cache
def fees(request, export=False):
    if request.user.role != User.Role.ADMIN:
        raise PermissionDenied
    form = FeeFilters(request.GET)
    valid = form.is_valid()
    query = urlencode({key: val for key, val in form.cleaned_data.items() if val}) if valid else ""
    rows = []
    unavailable = False
    if valid:
        try:
            rows = fetch_fees(request.session.session_key, query)
        except FeesUnavailable:
            unavailable = True
    if export:
        if not valid or unavailable:
            return HttpResponse("Fee report unavailable. Check the filters and try again.",
                                status=503 if unavailable else 400)
        data = render_fee_pdf(rows, form.cleaned_data)
        return HttpResponse(data, content_type="application/pdf",
                            headers={"Content-Disposition": 'attachment; filename="membership-fees.pdf"'})

    return render(request, "workspace/fee_report.html", {
        "component": "reports", "page_title": "Membership fees",
        "filters": form, "fees": rows, "export_query": query,
        "unavailable": unavailable, "filters_valid": valid,
    }, status=503 if unavailable else 200 if valid else 400)


def render_fee_pdf(rows, criteria):
    start, end, plan = (criteria[key] for key in ("start", "end", "plan"))
    summary = f"Verification dates (EAT): {start or 'Any'} to {end or 'Any'} | Plan: {plan or 'All'}"
    lines = [
        f"{row['plan'].title()} | {row['purpose'].title()} | {row['provider'].title()} | "
        f"{row['count']} payment(s) | {row['total']} {row['currency']}"
        for row in rows
    ] or ["No verified fees match the filters."]
    pages = []
    for offset in range(0, len(lines), 19):
        stream = _text(40, 544, "Membership Fee Report", font="F2", size=18)
        stream += _text(40, 519, summary, size=10)
        stream += _text(40, 503, "Sandbox data. Totals exclude provider fees.", size=10)
        for index, line in enumerate(lines[offset:offset + 19]):
            stream += _text(40, 475 - 22 * index, line, size=11)
        pages.append(stream)
    return _build_pdf(pages)
