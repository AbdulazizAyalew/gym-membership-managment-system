# Required provider contracts

Registration: GET /registration/api/v1/applications/{uuid}/ with the admin session cookie. 200 JSON contains id, account_id, full_name and plan. 401/403/404/503 mean failure. Implemented in registration.

Payments (reserved for the next component): GET /payments/internal/v1/verified/{payment_id}/ with X-Service-Key. 200 JSON: id (UUID), verified (true only after server verification including amount/currency against the payment order), application_id (UUID), account_id (UUID), plan (monthly/quarterly/yearly), purpose (initial/renewal). The response id must equal the requested payment reference. Failures must not return verified=true. This endpoint is not implemented yet.

Notifications stub: consume persisted NotificationEvent rows through a future delivery adapter. Fields: id (UUID, deduplication key), membership_id (UUID), kind (application_approve/application_reject/membership_initial/membership_renewal/membership_suspend/membership_exit), created_at (timestamp). No delivery is claimed; a published event contract and transport will be agreed with the notification owner. Other services must not access approval tables directly.
