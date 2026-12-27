# Required provider contracts

Registration: GET /registration/api/v1/applications/{uuid}/ with the admin session cookie. 200 JSON contains id, account_id, full_name and plan. 401/403/404/503 mean failure. Implemented in registration.

Payments (implemented): GET /payments/internal/v1/verified/{payment_id}/ with X-Service-Key. 200 JSON: id (UUID), verified (true only after server verification including amount/currency against the payment order), application_id (UUID), account_id (UUID), plan (monthly/quarterly/yearly), purpose (initial/renewal). The response id must equal the requested payment reference. Failures must not return verified=true. Implemented by payments; see payments.openapi.json.

Notifications consumes persisted NotificationEvent rows using the [notification feed contract](notifications.md). Other services must not access approval tables directly.
