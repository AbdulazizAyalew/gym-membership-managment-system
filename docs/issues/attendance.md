# Build gym check-ins, visit history and attendance milestones

**Owner:** Abdulrezaq Mohammed

Front desk staff need to validate scans, and members need a record of their visits.

- [x] Accept check-ins through an authenticated staff flow. Resolve the scanned membership through the published Approval interface and accept entry only for an active, unexpired membership.
- [x] Reject invalid codes, expired memberships and unavailable eligibility checks. Make the result clear at the front desk.
- [x] Allow one open visit per member and enforce it server-side, including simultaneous requests. Repeat scans report the open visit instead of recording another.
- [x] Let members check themselves out, and show the current occupancy from visits without a checkout.
- [x] Show members only their own recent visits, with the date, check-in time and checkout time.
- [ ] Provide accepted visit timestamps to Reports through a documented interface.
- [ ] Award a tenth-visit milestone and a three-week streak. Define the streak as at least one accepted visit per local calendar week for three consecutive weeks. Verify the week boundary and ensure retries do not award the same milestone twice.

**UI handoff:** `/workspace/attendance/` → `services/accounts/templates/workspace/attendance.html`. The admin branch contains the check-in input and result area. The member branch is for visit history and milestone progress.
