# Notification events

See [the OpenAPI contract](notifications.openapi.yaml) for the HTTP request and response schemas.

The Accounts worker sends form-encoded POST requests to
`/registration/internal/v1/notifications/` and `/approval/internal/v1/notifications/`.
Both require `X-Service-Key` matching `NOTIFICATIONS_SERVICE_KEY`. Missing configuration
or a bad key returns 403. A browser session grants no access. Use a private network
or HTTPS. Responses are JSON and must not be cached.

* `action=poll` returns `{"events": [...]}` with up to 100 pending events, oldest first.
  Each includes a stable UUID `id`, `kind`, ISO timestamp `created_at`, `account_id`,
  `application_id`, `full_name` and `plan`. Registration uses the application UUID
  for `application_submitted`. Approval includes `membership_id` and nullable
  ISO date `expires_on`. Its event kinds are `application_approve`, `application_reject`,
  `membership_initial`, `membership_renewal`, `membership_suspend`, `membership_exit`,
  `membership_expired`, `reminder_7` and `reminder_1`.
* `action=ack` with one or more repeated `id` fields returns `{"ok": true}`.
  Acknowledge only after committing the inbox and email queue in Accounts.
  Repeating a poll or acknowledgement is safe. A failed acknowledgement can
  replay the same event. Invalid UUIDs return 400.
* Approval also accepts `action=eligible&id=<event UUID>` and returns
  `{"eligible": true}` or `{"eligible": false}` for rechecking scheduled
  deliveries, or 404 for an unknown event.

Approval schedules due events on poll using Africa/Addis_Ababa calendar dates.
An active membership is valid until the start of its expiry date. Expiry can
catch up after downtime. Reminders are valid only on the exact offset day
for the current active term. A unique constraint covers membership, expiry date
and scheduled kind. Renewal leaves old inbox history intact.
