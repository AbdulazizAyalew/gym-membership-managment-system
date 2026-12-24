# Approval component and code defense guide

## What to read first

1. `models.py`: Membership stores a review and membership period. Application and account IDs refer to other services; they are UUID values, not shared database relations. UsedPayment stops a transaction being used twice. NotificationEvent is a durable hand-off stub for the notification teammate.
2. `services.py`: business rules in ordinary functions. `review` accepts or rejects an application. Approval starts at awaiting_payment. `apply_payment` checks the server-verified payment belongs to this account, application, plan and purpose before activating or extending membership. `change_status` allows only the listed suspend/exit transitions.
3. `clients.py`: required interfaces for registration and payment. Calls have timeouts. Missing payment configuration returns a failure, so fake success cannot activate a member.
4. `views.py`: HTTP input, role checks and responses. Only admins can review or change status. A member can see only their own ID. Browser writes require CSRF tokens.
5. `tests.py`: examples of allowed and rejected operations.

## Questions to practice

- Why separate services? Each component owns one responsibility and database. HTTP contracts allow another implementation to replace it.
- Why transactions? A state change, payment-use record and notification event must commit together or all roll back.
- Why select_for_update? PostgreSQL locks a membership row so simultaneous renewals are processed in order. SQLite unit tests do not demonstrate PostgreSQL locking.
- Why a unique payment ID? Two requests must not extend membership with the same payment. The database constraint also guards concurrent requests.
- Why does approval not activate membership? Fees must be confirmed by the payments service on the server first.
- Why calendar months? Monthly, quarterly and yearly mean 1, 3 and 12 calendar months, with the day clamped at month end. expires_on is an exclusive end date; entry is invalid on that date. Suspension does not pause the expiry clock. Exited and rejected memberships cannot be renewed. These are demo policies for the team to review.
- What does the QR store? An opaque random UUID, with no personal data. It is an identifier, not proof that membership is currently active. Attendance must check live membership status when implemented.

## Provided and required interfaces

Provides admin review/actions, own ID card and QR image. Requires accounts session validation, registration application lookup, verified-payment lookup and a notification event consumer (currently only a hand-off stub). The registration service now exposes an admin-protected detail endpoint for approval. Review decisions remain in approval, not registration.

Composition is hierarchical across deployed services; integration is direct HTTP through contracts. Notification events will enable event-driven loose coupling when the teammate adds a consumer.

## Running and verification

```bash
source /home/jaedeen/Work/django-env/bin/activate
pip install -r services/approval/requirements.txt
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only python services/approval/manage.py migrate
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only python services/approval/manage.py runserver 127.0.0.1:8002
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only python services/approval/manage.py test approval
```

Tests automatically create and migrate an isolated test database. Sign in at localhost:8000, submit an application at localhost:8001/registration/apply/, then sign in as admin and open localhost:8002/approval/. Enter the application UUID to approve/reject. The result returns JSON. Membership action forms are on the dashboard. The member ID is at /approval/card/.

Verified: 7 approval unit/HTTP tests with SQLite and mocked dependencies. QR rendering is not verified because qrcode could not be downloaded here. Payment activation is tested with verified-data doubles; the payment component now provides this interface; a real Chapa sandbox run is still pending. Docker execution, PostgreSQL concurrency, notification delivery, public sign-up, attendance verification and live integration are unfinished. QR generation code returns 503 if its library is missing. The teammate notifications service still needs delivery/retry and renewal reminders. The final whole-system ball-and-socket diagram and CI remain pending.
