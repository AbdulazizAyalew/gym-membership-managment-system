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
