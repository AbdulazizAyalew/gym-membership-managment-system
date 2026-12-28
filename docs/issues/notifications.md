# Notifications

**Owner** Abdulaziz MohammedSani

## Try both channels

Run `./dev up --build` to start the full stack and apply migrations. This also adds a random
`NOTIFICATIONS_SERVICE_KEY` if an older local `.env` lacks one. For plain Compose, set
that key yourself. Use a separate, randomly generated value.

1. Create an admin with `./dev admin`. Sign in as a member in a separate browser profile and submit an application.
2. Open **Notifications** as the admin. The message includes the applicant name, plan, application ID and **Manage members** link. Approve or reject the application there.
3. Refresh **Notifications** in both profiles after the next worker cycle. Each active admin gets an inbox entry and email for the submission and a separate alert in both channels for approval or rejection. Both admin messages identify the applicant, plan and application ID and link to **Manage members**. The member gets the decision and later membership updates for activation, renewal, suspension, exit or expiry. Issue reports remain in-app only.
4. Try **Mark as read** and **Mark all as read**. Each action affects only that account and role, including when marking all across pages.
5. Open [Mailpit](http://localhost:8025/) to inspect the corresponding test emails. Mailpit is a shared local test mailbox. Anyone with access to it can see all captured messages. Use test data.

## Delivery and retries

The `notifications` container runs the Accounts command `python manage.py process_notifications --watch`.
Every 30 seconds it polls both [event feeds](../../contracts/notifications.md), stores inbox rows and sends due email.
The worker starts with all unacknowledged submissions and Approval events, including existing records after an upgrade.
Run `./dev logs notifications` to check progress. Restart this worker after editing its Python code.

Approval checks the current active term in Addis Ababa time. Reminders go out 7 days and 1 day before
expiry, once per membership, date and offset. Renewal changes the dates automatically. A suspended or
ended membership is ineligible. Missed reminder days are skipped. Expiry notices catch up after downtime.

Accounts commits all recipients of an event before acknowledging it. Replays preserve read and email state.
Each row has its own email attempt count and next retry time. Failures retry after 1, 2, 4, 8, 16 and
32 minutes, then hourly. Scheduled mail is checked against Approval before sending, including retries.
Stale mail is cancelled and previous inbox entries remain visible.

To retry failed email immediately without polling for new events, run this against the development stack.

```sh
docker compose -f compose.yaml -f compose.dev.yaml exec notifications python manage.py process_notifications --email-only --retry-failed
```

Each run handles up to 100 events per source and 100 emails. A five-minute lease lets another worker
recover interrupted sends. SMTP can accept an email just before a worker loses its connection or stops.
That ambiguous outcome can cause a repeated email on retry. Event replay alone does not resend successful mail.

## External SMTP

For real delivery, set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and
`DEFAULT_FROM_EMAIL` in the local environment. Choose `EMAIL_USE_TLS=true` for STARTTLS or
`EMAIL_USE_SSL=true` for implicit TLS according to the provider. Never enable both.
Set `APPROVAL_BROWSER_URL` to the public origin of the Approval service so email links work
outside localhost. Recreate the worker after changing its environment. Keep credentials out of Git.

## Verify

Run `./dev test accounts`, `./dev test registration` and `./dev test approval` for component tests.
For the HTTP and SMTP smoke test, install `services/approval/requirements.txt` and `requirements-dev.txt`
in a local virtual environment and run `python scripts/test_browser_flow.py` from the repository root.
It uses temporary databases and an isolated local SMTP receiver, including a simulated outage.
