# Build equipment issue reporting and maintenance tracking

**Owner:** Unassigned

Members need to report broken equipment, and admins need to track when it can return to use.

- [ ] Provide an equipment list so members can choose an item, describe the problem and submit a report.
- [ ] Show members their own submissions and the latest equipment status.
- [ ] Give admins a queue of reports and controls to set equipment status to available, under maintenance or repaired.
- [ ] Record who changed each status and when. Keep changes to an item consistent if it has more than one open report.
- [ ] Test validation, successful submission, role access, status changes and unavailable service states.

**UI handoff:** `/workspace/issues/` → `services/accounts/templates/workspace/issues.html`. Members can submit an equipment issue alongside website issues and recommendations, and admins can review the issue queue. Equipment inventory and availability are a separate follow-up; closing an issue does not change an item's maintenance status.
