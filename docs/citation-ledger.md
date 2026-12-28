# Libraries and assistance ledger

Update this list when a component is added. For the final submission, add version numbers from the installed environment, official source URLs, each teammate's contributions and the actual dates.

| Item | Used for | Why selected / assistance |
| --- | --- | --- |
| Django (third-party library) | Accounts user model, password hashing, sessions, CSRF, templates and test runner | Mature built-in authentication and framework already selected for the project. |
| psycopg | PostgreSQL connection for accounts | Django-supported PostgreSQL adapter. |
| Gunicorn | Accounts container HTTP process | Standard WSGI runtime for Django. |
| WhiteNoise | Accounts static files | Simple static-file delivery in one web image. |
| PostgreSQL | Accounts persistence | Required shared technology; accounts owns its own database. |
| Docker / Compose | Build and run accounts + database | Required independent service packaging. |
| ChatGPT / Codex | Helped design accounts boundary, draft code, tests, OpenAPI contract and explanation | AI assistance; team must review, understand, adapt and cite the contribution. |

Reference: SWEG5107 assignment PDF supplied by the team. The assignment requires citing all reused libraries, services, tools and AI assistance. No real member data or payment credentials are used.

Registration step: Codex drafted the application form, model, HTTP identity adapter, migration, tests, container wiring and contract. Python standard-library urllib is reused for HTTP to avoid adding a client dependency. No new third-party libraries were added.

Verified environment versions: Django 5.2.20, WhiteNoise 6.12.0, psycopg 3.3.11 and Gunicorn 23.0.0. Codex ran accounts (7 passed) and registration (3 passed) tests using SQLite and checked migration consistency for both components.

Approval: Codex drafted review/state transitions, payment-consumption checks, QR endpoint, notification hand-off stub, HTTP adapters, tests, contract and code-defense guide. qrcode (https://pypi.org/project/qrcode/) was selected for standard QR SVG generation without Pillow; dependency is declared but download/rendering was unavailable in this environment. Python calendar handles calendar-month end dates.

Payments step: Codex helped implement the payment model, adapter Protocol, mock and Chapa v1 test adapters, fee snapshots, verification rules, HTTP contracts, templates, container configuration, unit tests and cross-component contract test. No new third-party payment SDK was added; Python urllib/json/decimal were reused to keep the adapter readable. Chapa test service was selected because it offers sandbox ETB payments and server verification, as required by the assignment. Sources: https://developer.chapa.co/integrations/accept-payments ; https://developer.chapa.co/integrations/verify-payments ; https://developer.chapa.co/integrations/responses ; https://developer.chapa.co/integrations/test-mode-vs-live-mode . Live sandbox behavior has not been verified.

Payment-step verification: payments 10 tests, approval 8 tests, registration 3 tests and accounts 7 tests passed (28 total), plus the isolated payments-to-approval contract test. Payment migration consistency, Compose configuration and diff whitespace checks passed. SQLite was used; PostgreSQL, Docker execution and live Chapa test checkout remain unverified.

UI step: Codex helped create the shared responsive HTML/CSS template, member sign-up, account dashboard, application and membership views, payment pages, list-based admin workflow, private payment-list contract and related tests. No new UI libraries were added. Django template inheritance is reused. Browser visual inspection could not run due to Chromium sandbox restrictions; 33 component tests plus the contract test passed.

Session UI refinement: Codex adjusted shared CSS and role-aware navigation. Signed-out users see authentication actions, members see membership actions, and admins see management navigation. Added navigation role test. Accounts 11, approval 9, payments 11 and registration 3 tests passed. Browser appearance remains unverified.

Session repair: Codex removed visible password help text (validators retained), stopped non-accounts services from interpreting or deleting the accounts session cookie, and handled identity-provider timeouts. Component suites and cookie-preservation regression passed. Docker logs were unavailable; the specific reported 500 still needs confirmation after rebuild.

Connected-flow repair: Codex fixed template identity fallback and no-membership payment handling, added role-aware error links, container error logging and a real four-service HTTP/CSRF/cookie smoke test using isolated data. No new libraries were added.

Application pricing: Codex added three plan price cards using a public fee contract from payments, with an unavailable state instead of hardcoded fallback fees. Registration 6 and payments 13 tests passed. No new library added.

UI copy: Codex removed classroom and implementation wording from member-facing templates, simplified checkout labels and footer, and retained the existing payment sandbox behavior.

Checkout UI: Codex replaced the redundant purpose selector with a membership-derived payment action. Chapa mode creates/initializes the order and redirects to the provider-hosted payment-method selection. Mock mode keeps its own label. No supported bank methods are fabricated.

Chapa v2: Codex added a private-test-key adapter, integer-cent conversion, stable idempotency keys, unique short references with a backfill migration and API-version snapshots. Official sources: https://docs.chapa.global/docs/v2/integrations/accept-payment ; https://docs.chapa.global/docs/v2/integrations/verify-payment . Unit tests passed with provider doubles; real sandbox checkout remains unverified.

Checkout tab behavior: Codex changed Chapa payment forms and checkout links to open in a new tab with opener isolation. Mock and verification actions remain in the current tab.

Member welcome page: Codex replaced the action-card grid with a personalized greeting, a single primary membership link and a quiet first-time application link. Decorative artwork uses CSS only; no fabricated membership data or third-party asset was added.

Sign-out UI: Codex replaced the combined account/sign-out link with a dedicated POST sign-out button in shared navigation. Added explicit local trusted origins and tested cross-service sign-out with CSRF plus rejection of an unrelated origin.

Attendance component: Claude helped implement checkout, one open visit per member, occupancy and the camera fallback, with tests. jsQR 1.4.0 (https://github.com/cozmo/jsQR, Apache-2.0) was added for browsers without built-in QR detection.
