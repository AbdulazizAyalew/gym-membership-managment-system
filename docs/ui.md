# Connected Django template UI

The shared base template in ui/base.html contains responsive styling and navigation. scripts/sync_ui.py copies it into each independent service image. Service templates extend that base and render real database data. There is no frontend framework or JavaScript build step.

Accounts owns public sign-up. MemberSignupForm lists only public fields, normalizes email and checks password rules. The view always creates a member with staff/superuser flags disabled, even if somebody edits the submitted form. Admin creation stays in Django admin or createsuperuser. Logging in and creating accounts are separate from submitting a membership application.

Approval obtains application and verified-payment lists through HTTP clients. It excludes reviewed applications and used payments in the admin workspace. Selecting a payment does not bypass checks: the action endpoint still fetches and validates the selected payment on the server. Browser forms redirect to the dashboard; API callers keep JSON responses. Error pages use ordinary HTTP error status codes and avoid exposing exception details.

Payments owns the new service-key-protected, account-filtered verified-payment list endpoint. Approval uses it for dropdown choices. No component reads another component's database.

To explain the code: templates show data; forms validate user input; views check roles and route requests; services enforce rules; clients call contracts; models store data. Each part has one job.

Run docker compose up --build -d, then open http://localhost:8000/. A member creates an account, opens Profile → Application, waits for review, pays, and views their ID. Admins review applications and apply verified payments from lists. The sidebar follows the current role. Reports, notification delivery, attendance and equipment workflows still need their component APIs.

Verification: 10 accounts tests, 9 approval tests, 11 payment tests and 3 registration tests passed (33 total), plus the payment-to-approval contract test. Tests cover sign-up privilege escalation, duplicate/weak credentials, CSRF, rendered admin lists and payment-list privacy. Templates render through Django's test client. Browser screenshot validation was blocked by Chromium sandbox restrictions; live Docker and mobile visual checks remain pending. No migrations were added for this UI step.

## Connected-flow repair

Navigation now reads identity already validated by the view; rendering an error page never makes another identity HTTP call. This removes a registration error path where a missing top-level client import could cause an exception during error rendering. Payments treats approval's 404 as no membership rather than an upstream outage, and hides checkout until approval. Error-page navigation follows the known role. Unexpected server errors are sent to container logs with DEBUG disabled.

Run `python scripts/test_browser_flow.py` to start four real HTTP Django services with temporary SQLite databases and exercise sign-up, cookie-preserving cross-service navigation, CSRF-protected registration, admin review, mock settlement and activation. The test does not replace HTTP transport. Docker/PostgreSQL execution still needs validation on the user's machine.

## Component workspaces

Accounts serves these pages behind its existing session. The component services
will own their records and publish interfaces for the Accounts UI to consume.
Notifications and reports show unavailable states while their component APIs are pending. The report filter form retains and validates URL criteria
today. No sample records are shown.

| Workspace | Member | Admin | Backend ticket draft |
| --- | --- | --- | --- |
| `/workspace/notifications/` | Member inbox | Admin inbox | [Notifications](issues/notifications.md) |
| `/workspace/reports/` | — | Membership reports, export and usage | [Reports](issues/reports.md) |
| `/workspace/attendance/` | QR code, checkout, visit history and milestones | Front desk check-in and occupancy | [Attendance](issues/attendance.md) |
| `/workspace/issues/` | Submit website issues, equipment issues or recommendations and follow their status | Review and update reports | [Equipment maintenance](issues/equipment-maintenance.md) |

Use `services/accounts/accounts/workspace/` as the integration point for
page data. Keep list, empty and service error states distinct. Add authenticated
POST actions with CSRF protection for mutations and enforce ownership and roles
at the component API as well as in Accounts. Once data is available, replace
each placeholder with its corresponding list or result and enable controls
only when their actions are wired.


## Sessions and check-in

Accounts owns the database-backed session. Its default lifetime is twelve hours
and can be changed via `SESSION_COOKIE_AGE` (seconds). Use the same browser
hostname for all services (localhost or 127.0.0.1), since the cookie is scoped
to that hostname. Browser GET requests with an expired session return to sign-in.
A dependency outage displays a retry state and does not clear the session.

Member Attendance uses the current Accounts session to show and download the
QR from Approval only for an active, unexpired membership. Admin Attendance
accepts input from the camera, a keyboard QR scanner or a pasted code. The camera
uses the browser's own QR detection when it has it and the bundled jsQR
library (Apache-2.0, `static/workspace/vendor/`) otherwise. Browsers only allow
camera access over HTTPS or on localhost.

Accounts records check-ins after Approval validates the code. A visit stays open
until the member checks out from their Attendance page. A database constraint
allows one open visit per member, so repeat scans report the existing visit
instead of recording another. The admin can then check the member out, which
covers a forgotten checkout. The recorded time is when the admin does it.
Checkout does not need an active membership.
Occupancy is the number of open visits. Signed-in pages refresh it every ten
seconds from `GET /workspace/attendance/occupancy/`, which returns
`{"occupancy": <count>}`. Visits recorded before checkout existed are closed at
their check-in time by migration `0004_checkin_checkout`.

Issues and check-ins are currently
stored in Accounts. Issue status updates are role-protected and retain a
timestamped, admin-attributed history. Run its migrations before loading those
pages.
