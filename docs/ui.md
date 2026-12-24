# Connected Django template UI

The shared base template in ui/base.html contains responsive styling and navigation. scripts/sync_ui.py copies it into each independent service image. Service templates extend that base and render real database data. There is no frontend framework or JavaScript build step.

Accounts owns public sign-up. MemberSignupForm lists only public fields, normalizes email and checks password rules. The view always creates a member with staff/superuser flags disabled, even if somebody edits the submitted form. Admin creation stays in Django admin or createsuperuser. Logging in and creating accounts are separate from submitting a membership application.

Approval obtains application and verified-payment lists through HTTP clients. It excludes reviewed applications and used payments in the admin workspace. Selecting a payment does not bypass checks: the action endpoint still fetches and validates the selected payment on the server. Browser forms redirect to the dashboard; API callers keep JSON responses. Error pages use ordinary HTTP error status codes and avoid exposing exception details.

Payments owns the new service-key-protected, account-filtered verified-payment list endpoint. Approval uses it for dropdown choices. No component reads another component's database.

To explain the code: templates show data; forms validate user input; views check roles and route requests; services enforce rules; clients call contracts; models store data. Each part has one job.

Run docker compose up --build -d, then open http://localhost:8000/. A member creates an account, applies, waits for review, pays, and views their ID. Admins review applications and apply verified payments from lists. Reports, notification delivery and attendance screens remain the teammates' responsibility.

Verification: 10 accounts tests, 9 approval tests, 11 payment tests and 3 registration tests passed (33 total), plus the payment-to-approval contract test. Tests cover sign-up privilege escalation, duplicate/weak credentials, CSRF, rendered admin lists and payment-list privacy. Templates render through Django's test client. Browser screenshot validation was blocked by Chromium sandbox restrictions; live Docker and mobile visual checks remain pending. No migrations were added for this UI step.

## Connected-flow repair

Navigation now reads identity already validated by the view; rendering an error page never makes another identity HTTP call. This removes a registration error path where a missing top-level client import could cause an exception during error rendering. Payments treats approval's 404 as no membership rather than an upstream outage, and hides checkout until approval. Error-page navigation follows the known role. Unexpected server errors are sent to container logs with DEBUG disabled.

Run `python scripts/test_browser_flow.py` to start four real HTTP Django services with temporary SQLite databases and exercise sign-up, cookie-preserving cross-service navigation, CSRF-protected registration, admin review, mock settlement and activation. The test does not replace HTTP transport. Docker/PostgreSQL execution still needs validation on the user's machine.
