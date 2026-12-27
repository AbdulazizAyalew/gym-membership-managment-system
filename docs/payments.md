# Payments: code explanation and setup

## How the code works

Read `payments/models.py` first. A Payment stores an order: who pays, which application and plan it covers, its purpose, the fee and provider. The order keeps the fee that existed when it was created; changing future fees does not change old orders. DecimalField avoids floating-point rounding in money.

Read `payments/adapters.py` next. PaymentAdapter is the provided adapter interface: `start(payment, customer)` returns a checkout link; `verify(payment)` returns evidence from the provider. MockAdapter simulates a payment. ChapaTestAdapter performs server-side HTTPS requests. Both use the same methods, so services.py does not need provider-specific payment rules. This is the adapter pattern. Python Protocol documents the expected methods without making students learn an inheritance framework.

`payments/services.py` holds business rules. create_payment gets the plan from approval, not from a browser field. The server sets the fee. A request UUID makes a repeated form submission return the same order; different inputs with the same UUID are rejected. start_payment prepares checkout. verify_payment checks paid status, reference, amount, currency and test mode before recording verified. Repeating verification returns the same result. Transactions and PostgreSQL row locks prevent simultaneous operations from updating the same order out of order.

`payments/views.py` handles HTTP. Members see only their own orders. Unsafe browser requests need CSRF. The private verified-payment endpoint requires a separate service key; approval consumes it and records that the payment was used. A browser return URL never proves payment. Opening an existing Chapa order checks it with the provider. Members can also choose Check payment status to retry. Checkout starts from a same-origin POST and opens Chapa from a link on the order page. This demo has no webhook endpoint.

## Interfaces and ownership

Provided: fee display, order creation/start/verification, mock simulation and private verified-payment lookup. Full contract: contracts/payments.openapi.json. Required: accounts session identity, approval's own-membership lookup, PostgreSQL and the selected payment provider. Other components must not read payment tables.

The approval lookup /approval/api/v1/me/ was added as a narrow integration change. It returns the signed-in user's application ID, account ID, plan and status. Payments can be created only for approved applications awaiting initial payment or active memberships being renewed. Approval still makes the final state transition; payments never changes approval's database.

Composition: hierarchical deployment of services. Integration: direct HTTP through contracts; mock and Chapa are interchangeable adapters. Notifications, reports and attendance are owned by teammates. No email, report or attendance business logic was implemented in this step.

## Start with the mock demo

1. Activate the existing environment and enter this repository:

   ```bash
   source /home/jaedeen/Work/django-env/bin/activate
   cd '/home/jaedeen/Documents/Component Assignment/gym-membership-managment-system'
   ```

2. If you have no `.env`, copy `.env.example` to `.env`. If it already exists, add only the missing settings from the example. In your editor, set DJANGO_SECRET_KEY, ACCOUNTS_SERVICE_KEY and PAYMENTS_SERVICE_KEY to three different random secrets. Keep PAYMENT_PROVIDER=mock and CHAPA_TEST_SECRET_KEY blank. Never commit `.env`. You can generate each secret locally with `python -c 'import secrets; print(secrets.token_urlsafe(32))'`.
3. Run `docker compose up --build`. It builds four independent web images with four private PostgreSQL databases and applies their migrations. This requires your Docker daemon to be running and accessible to your user. If Docker reports a permission error, share the error text; do not change system socket permissions.
4. Create an admin with `docker compose exec accounts python manage.py createsuperuser`. Members can create their own account at http://localhost:8000/signup/. Use synthetic details for the demo.
5. Sign out of admin. Sign in as the member at http://localhost:8000/login/ and apply at http://localhost:8001/registration/apply/. The admin workspace will list the submitted application.
6. Sign in as admin at port 8000 and approve the application from its card at http://localhost:8002/approval/. Approval will show awaiting_payment.
7. Sign in as the member again. Open http://localhost:8003/payments/. Create an initial payment, open it, optionally prepare checkout, and choose Simulate successful payment (mock). Record the payment UUID. Mock mode moves no money.
8. Sign in as admin. On the approval dashboard choose activate for that membership, select the verified payment and submit. Sign in as the member again and open http://localhost:8002/approval/card/.
9. For renewal create a new payment with purpose renewal, complete/verify it, then use the admin renew action with that new payment UUID. Reusing a consumed payment must fail.

Use the same `localhost` hostname everywhere because this local demo shares session cookies across ports. A shared production gateway remains unfinished. Simple forms sometimes return JSON instead of redirecting; use the browser back button to return to the dashboard.

## Chapa test mode setup (optional after the mock flow)

The adapter supports Chapa v1 test keys (CHASECK_TEST-) and v2 private test keys (CHAPA_TEST_). It rejects live credentials. New orders store their API version so an environment change does not silently reinterpret an existing order.

1. Open https://dashboard.chapa.co and sign in/create your merchant test account.
2. In test mode, open Settings / API Keys and obtain the private test secret for your account. If your account instead uses another dashboard or key prefix, tell us only the API version or prefix, never the full secret. The adapter may need updating for that account's API.
3. Put the test secret in CHAPA_TEST_SECRET_KEY in your local ignored `.env`. Set PAYMENT_PROVIDER=chapa. Leave PAYMENTS_PUBLIC_URL=http://localhost:8003 for a checkout opened in your own browser. Use synthetic names and the provider's test payment details.
4. Run `docker compose up --build -d payments`. Create a **new** order; old orders retain their original provider. Choose Prepare checkout, then Open Chapa test checkout. After the provider returns you to the order, press Verify payment on server.
5. Only after verification succeeds should an admin activate or renew membership with that payment UUID. A timeout or mismatch must leave it pending.

No new dependencies are needed for payments beyond the existing accounts requirements. For QR rendering, install `pip install -r services/approval/requirements.txt` in the local environment; Docker installs those requirements during its build.

## Tests and remaining limits

```bash
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only python services/payments/manage.py test payments
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only python services/payments/manage.py makemigrations --check --dry-run
python scripts/test_payment_contract.py
```

Unit tests and the contract script create and migrate isolated databases automatically. For a development database run `manage.py migrate` explicitly; `makemigrations --check` does not apply migrations.

Verified with Django 5.2.20: 10 payment tests and a cross-component contract test. The latter executes the real payment endpoint and approval consumer in separate processes/databases, replacing only HTTP transport. Chapa unit tests use provider doubles, not live network calls.

Unverified: a real Chapa sandbox checkout, Docker/PostgreSQL execution and PostgreSQL concurrency behavior. Provider timeouts leave orders available for retry/verification; initialization timeout reconciliation is manual in this demo. Refunds, payment cancellation, automatic membership activation, webhook delivery, the production gateway are not implemented. The fee values 500/1400/5000 ETB are explicit demo configuration, not real gym prices. QR runtime verification remains pending until qrcode is available.

## Practice questions for the presentation

- Why is Decimal used? It represents decimal fees without binary floating-point rounding.
- Can a member change the amount in the form? No; the server reads the approved plan and sets the fee.
- Why is a return URL insufficient? Anyone can visit a URL; the server must verify with the provider.
- Why store a payment snapshot? Old orders must retain their original price and provider.
- Why do we need two interfaces? The adapter isolates provider details; the private HTTP endpoint lets approval use verified results without reading payment tables.
- What happens on repeated clicks? The same request UUID returns the same order; verified results are stable; approval prevents consuming a payment twice.
- What did teammates implement? They will own notifications, reports and attendance. This payment step adds none of their feature logic.

## Chapa v2 setup

Set PAYMENT_PROVIDER=chapa and CHAPA_TEST_SECRET_KEY to your private CHAPA_TEST_ key in the ignored local .env. Never paste the key in chat or commit it. Rebuild with `docker compose up --build -d payments`; startup automatically applies migration 0002. Create a new payment, then Pay with Chapa opens the provider's payment methods. Existing mock orders remain mock.

The v2 implementation uses https://api.chapa.global/v2/payments/hosted, stable Idempotency-Key, a unique merchant reference of 20 characters, and integer cents. Verification uses /v2/payments/{merchant_reference}/verify and requires SUCCESS plus matching amount, currency and reference. Test-only credentials bind verification to the sandbox; v2 may omit mode, but an explicit live mode is rejected.

v2 return URLs must be HTTPS. For localhost development no return URL is sent; after completing checkout, return to the payment-history page in the gym app, open the order and choose Check payment status. A deployed HTTPS PAYMENTS_PUBLIC_URL enables automatic return. Webhooks are not implemented.

Primary references: https://docs.chapa.global/docs/v2/integrations/accept-payment and https://docs.chapa.global/docs/v2/integrations/verify-payment. Unit tests use documented response doubles. A real provider call is still unverified.
