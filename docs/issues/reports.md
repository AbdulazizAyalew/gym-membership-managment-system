# Build membership reports, attendance summaries and PDF export

**Owner:** Abdulrezaq Mohammed

Admins need to review memberships and plan staffing around the gym’s busiest times.

- [ ] Accept optional start and end dates, plan and membership status. Agree which membership date the report filters on and state it on the screen and PDF. Use an inclusive date range in the gym’s local timezone.
- [ ] Return filtered membership results. Define how the derived expired status is calculated from an otherwise active membership and its expiry date. Use published component APIs for source data.
- [ ] Export the same filtered results as a PDF, with the selected criteria shown. Restrict the report and export to admins.
- [ ] Aggregate accepted attendance events by weekday and hour in `Africa/Addis_Ababa`. Show visit counts in both breakdowns, handle ties consistently and use the selected date range for usage. Clearly label whether plan and status also apply to usage.
- [ ] Verify reversed date ranges, empty results, unavailable attendance, timezone boundaries and matching on-screen/PDF results.

**UI handoff:** `/workspace/reports/` → `services/accounts/templates/workspace/reports.html`. Read the validated `start`, `end`, `plan` and `status` fields from `ReportFilters` in `services/accounts/accounts/workspace/reports.py`. Render membership rows and usage figures separately, and pass the same validated criteria to the export action.
