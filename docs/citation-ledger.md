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
