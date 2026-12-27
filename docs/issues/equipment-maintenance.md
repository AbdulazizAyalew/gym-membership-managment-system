# Equipment issue reporting and maintenance tracking

**Owner:** Unassigned

Members need to report broken equipment, and admins need to track when it can return to use.

- Members identify the equipment in their report and describe what's broken.
- Members see their own reports and the current equipment status.
- Admins can filter the issue queue by type and status, and update equipment status to under maintenance or repaired.
- Each status change records who made it and when, and the history is visible with the report.
- Website reports include the problem and an affected page or reproduction steps. Website issues and recommendations use open, in review and resolved statuses.

**UI handoff:** `/workspace/issues/` → `services/accounts/templates/workspace/issues.html`. Equipment is identified by the member-entered name. This component tracks status per report and does not maintain inventory-wide availability.
