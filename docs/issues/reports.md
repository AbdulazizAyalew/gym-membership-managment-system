# Build membership reports, attendance summaries and PDF export

**Owner:** Abdulrezaq Mohammed

Admins need to review memberships and plan staffing around the gym’s busiest times.

- [x] Accept optional start and end dates, plan and membership status. Agree which membership date the report filters on and state it on the screen and PDF. Use an inclusive date range in the gym’s local timezone.
- [x] Return filtered membership results. Define how the derived expired status is calculated from an otherwise active membership and its expiry date. Use published component APIs for source data.
- [x] Export the same filtered results as a PDF, with the selected criteria shown. Restrict the report and export to admins.
- [x] Aggregate accepted attendance events by weekday and hour in `Africa/Addis_Ababa`. Show visit counts in both breakdowns, handle ties consistently and use the selected date range for usage. Clearly label whether plan and status also apply to usage.
- [x] Verify reversed date ranges, empty results, unavailable attendance, timezone boundaries and matching on-screen/PDF results.

**Implemented contract & defaults:**

- **Source API:** `GET /approval/api/v1/memberships/` (admin session required, `Cache-Control: private, no-store`) in `contracts/approval.openapi.yaml`. No database migrations were added.
- **Date filter:** inclusive `expires_on` in `Africa/Addis_Ababa`. Memberships without an expiry date (`awaiting_payment`, `rejected`) appear when no date range is set and are excluded when a date range is set.
- **Derived `expired` status:** `status == "active"` with `expires_on <= today` in `Africa/Addis_Ababa` (matching Approval's check-in/QR validity check).
- **PDF export:** `GET /workspace/reports/export.pdf` (admin-only, pure standard-library PDF 1.4 writer — no added package dependencies). Uses the exact same filter helper as `/workspace/reports/`.
- **Usage heat map:** accepted `CheckIn` rows in `Africa/Addis_Ababa` grouped into a 7 × 24 weekday × hour grid with darker shading for busier slots, exact counts in every slot, row/column totals, and deterministic tie handling (Mon–Sun, `00:00`–`23:00`). Uses only the `From`/`To` date range; plan and membership status apply only to memberships.

**UI handoff:** `/workspace/reports/` → `services/accounts/templates/workspace/reports.html`. Read the validated `start`, `end`, `plan` and `status` fields from `ReportFilters` in `services/accounts/accounts/workspace/reports.py`. Render membership rows and usage figures separately, and pass the same validated criteria to the export action.
