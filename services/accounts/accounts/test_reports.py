import io
import json
import re
from datetime import datetime, timedelta, timezone as dt_timezone
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from .approval_client import ApprovalUnavailable, membership_list
from .models import CheckIn, User
from .workspace.report_pdf import render_membership_report_pdf
from .workspace.reports import GYM_TZ, criteria_summary, filter_memberships

FIXED_NOW = datetime(2026, 12, 27, 19, 0, 0, tzinfo=dt_timezone.utc)  # 2026-12-27 22:00 EAT


def _sample_memberships():
    return [
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "application_id": "aaaa1111-1111-1111-1111-111111111111",
            "account_id": "bbbb1111-1111-1111-1111-111111111111",
            "full_name": "Abebe Active",
            "plan": "monthly",
            "status": "active",
            "expires_on": "2027-01-15",
            "effective_status": "active",
        },
        {
            "id": "22222222-2222-2222-2222-222222222222",
            "application_id": "aaaa2222-2222-2222-2222-222222222222",
            "account_id": "bbbb2222-2222-2222-2222-222222222222",
            "full_name": "Bekele Boundary",
            "plan": "monthly",
            "status": "active",
            "expires_on": "2026-12-27",
            "effective_status": "expired",
        },
        {
            "id": "33333333-3333-3333-3333-333333333333",
            "application_id": "aaaa3333-3333-3333-3333-333333333333",
            "account_id": "bbbb3333-3333-3333-3333-333333333333",
            "full_name": "Chaltu Suspended",
            "plan": "yearly",
            "status": "suspended",
            "expires_on": "2026-12-20",
            "effective_status": "suspended",
        },
        {
            "id": "44444444-4444-4444-4444-444444444444",
            "application_id": "aaaa4444-4444-4444-4444-444444444444",
            "account_id": "bbbb4444-4444-4444-4444-444444444444",
            "full_name": "Dawit Pending",
            "plan": "quarterly",
            "status": "awaiting_payment",
            "expires_on": None,
            "effective_status": "awaiting_payment",
        },
    ]


def _assert_valid_pdf_structure(testcase, pdf_bytes):
    testcase.assertTrue(pdf_bytes.startswith(b"%PDF-1.4\n"))
    testcase.assertTrue(pdf_bytes.endswith(b"%%EOF\n"))
    match = re.search(rb"startxref\n(\d+)\n%%EOF\n$", pdf_bytes)
    testcase.assertIsNotNone(match)
    xref_pos = int(match.group(1))
    testcase.assertTrue(pdf_bytes[xref_pos:].startswith(b"xref\n"))
    xref_lines = pdf_bytes[xref_pos:].splitlines()
    count = int(xref_lines[1].split()[1])
    testcase.assertEqual(len(xref_lines[2:2 + count]), count)
    for obj_id in range(1, count):
        entry = xref_lines[2 + obj_id]
        testcase.assertEqual(len(entry) + 1, 20)
        offset = int(entry[:10])
        testcase.assertTrue(pdf_bytes[offset:].startswith(f"{obj_id} 0 obj\n".encode("ascii")))


def _make_checkin(member, utc_dt):
    # Complete each visit before the next one, including samples one second apart.
    with patch("django.utils.timezone.now", return_value=utc_dt):
        return CheckIn.objects.create(member=member, checked_out_at=utc_dt + timedelta(seconds=1))


class ReportsTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("member@example.test")
        self.admin = User.objects.create_superuser("admin@example.test", "test-password")
        self.reports_url = reverse("reports")
        self.export_url = reverse("reports-export-pdf")

    def test_reports_and_pdf_export_require_admin(self):
        self.assertRedirects(self.client.get(self.reports_url), f"{reverse('login')}?next={self.reports_url}")
        self.assertRedirects(self.client.get(self.export_url), f"{reverse('login')}?next={self.export_url}")
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(self.reports_url).status_code, 403)
        self.assertEqual(self.client.get(self.export_url).status_code, 403)

    @patch("accounts.workspace.reports.timezone.now", return_value=FIXED_NOW)
    @patch("accounts.workspace.reports.membership_list")
    def test_filters_and_derived_expired_match_screen_and_pdf(self, mock_list, _now):
        mock_list.return_value = _sample_memberships()
        self.client.force_login(self.admin)

        # Unfiltered: includes records without expiry dates.
        unfiltered = self.client.get(self.reports_url)
        self.assertEqual(unfiltered.status_code, 200)
        for name in ("Abebe Active", "Bekele Boundary", "Chaltu Suspended", "Dawit Pending"):
            self.assertContains(unfiltered, name)
        self.assertContains(unfiltered, "Export PDF")

        # Filter plan=monthly, status=expired, inclusive date range matching Bekele Boundary (expires 2026-12-27).
        params = {"start": "2026-12-27", "end": "2026-12-27", "plan": "monthly", "status": "expired"}
        screen = self.client.get(self.reports_url, params)
        self.assertEqual(screen.status_code, 200)
        self.assertContains(screen, "Bekele Boundary")
        self.assertContains(screen, "Active record")
        self.assertNotContains(screen, "Abebe Active")
        self.assertNotContains(screen, "Chaltu Suspended")
        self.assertNotContains(screen, "Dawit Pending")

        pdf_response = self.client.get(self.export_url, params)
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertIn("attachment", pdf_response["Content-Disposition"])
        self.assertIn("no-store", pdf_response["Cache-Control"])
        pdf_bytes = pdf_response.content
        _assert_valid_pdf_structure(self, pdf_bytes)
        self.assertIn(b"Bekele Boundary", pdf_bytes)
        self.assertNotIn(b"Abebe Active", pdf_bytes)
        self.assertNotIn(b"Chaltu Suspended", pdf_bytes)
        self.assertNotIn(b"Dawit Pending", pdf_bytes)
        self.assertIn(rb"2026-12-27 to 2026-12-27 \(inclusive\)", pdf_bytes)
        self.assertIn(b"Plan: Monthly", pdf_bytes)
        self.assertIn(b"Status: Expired", pdf_bytes)
        self.assertIn(b"Matching records: 1", pdf_bytes)
        self.assertIn(b"expires_on", pdf_bytes)
        self.assertIn(b"Africa/Addis_Ababa", pdf_bytes)

        # Active filter excludes boundary-expired membership.
        active_only = self.client.get(self.reports_url, {"status": "active"})
        self.assertContains(active_only, "Abebe Active")
        self.assertNotContains(active_only, "Bekele Boundary")

        # Date range excludes records with no expiry date.
        dated_all = self.client.get(self.reports_url, {"start": "2026-12-01", "end": "2027-01-31"})
        self.assertContains(dated_all, "Abebe Active")
        self.assertContains(dated_all, "Bekele Boundary")
        self.assertContains(dated_all, "Chaltu Suspended")
        self.assertNotContains(dated_all, "Dawit Pending")

    @patch("accounts.workspace.reports.membership_list")
    def test_reversed_date_range_rejected_on_screen_and_pdf(self, mock_list):
        self.client.force_login(self.admin)
        params = {"start": "2026-12-20", "end": "2026-12-10"}
        screen = self.client.get(self.reports_url, params)
        self.assertEqual(screen.status_code, 400)
        self.assertContains(screen, "Choose an end date on or after the start date.", status_code=400)
        self.assertContains(screen, 'disabled>Export PDF</button>', status_code=400)
        pdf = self.client.get(self.export_url, params)
        self.assertEqual(pdf.status_code, 400)
        self.assertNotEqual(pdf["Content-Type"], "application/pdf")
        mock_list.assert_not_called()

    @patch("accounts.workspace.reports.timezone.now", return_value=FIXED_NOW)
    @patch("accounts.workspace.reports.membership_list")
    def test_empty_results_and_pdf_escaping_and_pagination(self, mock_list, _now):
        mock_list.return_value = _sample_memberships()
        self.client.force_login(self.admin)
        params = {"plan": "yearly", "status": "active"}
        screen = self.client.get(self.reports_url, params)
        self.assertContains(screen, "No memberships match the selected criteria.")
        pdf = self.client.get(self.export_url, params)
        self.assertEqual(pdf.status_code, 200)
        _assert_valid_pdf_structure(self, pdf.content)
        self.assertIn(b"No memberships match the selected criteria.", pdf.content)
        self.assertIn(b"Matching records: 0", pdf.content)

        # Special characters and multi-page pagination.
        many_records = [
            {
                "id": f"00000000-0000-0000-0000-{idx:012d}",
                "full_name": f"Member ({idx}) \\ Test" if idx == 0 else f"Member {idx:02d}",
                "plan": "monthly",
                "status": "active",
                "expires_on": "2027-02-01",
            }
            for idx in range(25)
        ]
        rows = filter_memberships(many_records, {}, today=FIXED_NOW.astimezone(GYM_TZ).date())
        multi_pdf = render_membership_report_pdf(rows, criteria_summary({}), FIXED_NOW.astimezone(GYM_TZ))
        _assert_valid_pdf_structure(self, multi_pdf)
        self.assertIn(rb"Member \(0\) \\ Test", multi_pdf)
        self.assertIn(b"Page 1 of 2", multi_pdf)
        self.assertIn(b"Page 2 of 2", multi_pdf)

    @patch("accounts.workspace.reports.membership_list", side_effect=ApprovalUnavailable)
    def test_unavailable_approval_keeps_heatmap_and_blocks_pdf(self, _mock_list):
        _make_checkin(self.member, datetime(2026, 12, 1, 15, 0, tzinfo=dt_timezone.utc))  # Tue 18:00 EAT
        self.client.force_login(self.admin)
        screen = self.client.get(self.reports_url)
        self.assertEqual(screen.status_code, 200)
        self.assertContains(screen, "Membership data is temporarily unavailable")
        self.assertContains(screen, 'disabled>Export PDF</button>')
        self.assertContains(screen, "Tuesday 18:00-18:59: 1 visit")
        pdf = self.client.get(self.export_url)
        self.assertEqual(pdf.status_code, 503)

    @patch("accounts.workspace.reports.membership_list", return_value=[])
    @patch("accounts.workspace.reports.build_usage_heatmap", side_effect=DatabaseError("db down"))
    def test_unavailable_attendance_still_renders_membership_report(self, _mock_usage, _mock_list):
        self.client.force_login(self.admin)
        screen = self.client.get(self.reports_url)
        self.assertEqual(screen.status_code, 200)
        self.assertContains(screen, "Attendance data is temporarily unavailable")
        self.assertContains(screen, "No matching memberships")

    @patch("accounts.workspace.reports.membership_list", return_value=[])
    def test_usage_heatmap_timezone_boundaries_ties_and_plan_independence(self, _mock_list):
        # 2026-12-01 is Tuesday in Africa/Addis_Ababa (UTC+03:00).
        _make_checkin(self.member, datetime(2026, 11, 30, 20, 59, 59, tzinfo=dt_timezone.utc))  # Mon 23:59:59 EAT (out)
        _make_checkin(self.member, datetime(2026, 12, 1, 3, 0, 0, tzinfo=dt_timezone.utc))      # Tue 06:00:00 EAT (in)
        _make_checkin(self.member, datetime(2026, 12, 1, 16, 59, 59, tzinfo=dt_timezone.utc))   # Tue 19:59:59 EAT (in)
        _make_checkin(self.member, datetime(2026, 12, 1, 17, 0, 0, tzinfo=dt_timezone.utc))     # Tue 20:00:00 EAT (closed)
        _make_checkin(self.member, datetime(2026, 12, 2, 3, 0, 0, tzinfo=dt_timezone.utc))      # Wed 06:00:00 EAT (out of date range)

        self.client.force_login(self.admin)
        response = self.client.get(self.reports_url, {
            "start": "2026-12-01", "end": "2026-12-01", "plan": "yearly", "status": "rejected",
        })
        self.assertEqual(response.status_code, 200)
        usage = response.context["usage"]
        self.assertEqual(usage["total_visits"], 2)
        self.assertEqual(usage["hours"], [f"{hour:02d}" for hour in range(6, 20)])
        tuesday = usage["rows"][1]
        self.assertEqual(tuesday["label"], "Tue")
        self.assertEqual(tuesday["total"], 2)
        self.assertEqual(tuesday["cells"][0]["count"], 1)
        self.assertEqual(tuesday["cells"][0]["level"], 1)
        self.assertEqual(tuesday["cells"][-1]["count"], 1)
        self.assertEqual(tuesday["cells"][-1]["level"], 1)
        self.assertEqual(usage["rows"][0]["total"], 0)
        self.assertEqual(usage["rows"][2]["total"], 0)
        # Tied hours ordered chronologically: 06:00-06:59 then 19:00-19:59.
        self.assertEqual([h["label"] for h in usage["busiest_hours"]], ["06:00-06:59", "19:00-19:59"])
        self.assertContains(response, "plan and membership status apply only to the membership report")

        # Add a second Wed 06:00 visit and widen to 2026-12-02.
        _make_checkin(self.member, datetime(2026, 12, 2, 3, 10, 0, tzinfo=dt_timezone.utc))
        wider = self.client.get(self.reports_url, {"start": "2026-12-01", "end": "2026-12-02"})
        wider_usage = wider.context["usage"]
        self.assertEqual(wider_usage["total_visits"], 4)
        self.assertEqual(wider_usage["rows"][1]["cells"][0]["level"], 1)
        self.assertEqual(wider_usage["rows"][2]["cells"][0]["level"], 2)
        # Tie between Tue (2) and Wed (2) ordered Mon -> Sun.
        self.assertEqual([d["label"] for d in wider_usage["busiest_weekdays"]], ["Tuesday", "Wednesday"])

    @patch("accounts.approval_client.urlopen")
    def test_membership_list_client_validation_and_errors(self, mock_urlopen):
        with self.assertRaises(ApprovalUnavailable):
            membership_list("")

        mock_urlopen.return_value.__enter__.return_value = io.BytesIO(
            json.dumps({"memberships": _sample_memberships()[:1]}).encode("utf-8")
        )
        result = membership_list("session-123")
        self.assertEqual(len(result), 1)
        req = mock_urlopen.call_args.args[0]
        self.assertTrue(req.full_url.endswith("/approval/api/v1/memberships/"))
        self.assertEqual(req.get_header("Cookie"), "sessionid=session-123")

        mock_urlopen.return_value.__enter__.return_value = io.BytesIO(b'{"unexpected": []}')
        with self.assertRaises(ApprovalUnavailable):
            membership_list("session-123")

        mock_urlopen.side_effect = HTTPError(req.full_url, 403, "Forbidden", {}, None)
        with self.assertRaises(ApprovalUnavailable):
            membership_list("session-123")

        mock_urlopen.side_effect = URLError("refused")
        with self.assertRaises(ApprovalUnavailable):
            membership_list("session-123")
