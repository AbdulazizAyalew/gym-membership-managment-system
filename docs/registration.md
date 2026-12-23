# Registration component

Owns applications and their chosen monthly, quarterly or yearly plan. Provides an authenticated application form and an admin-only application list. Requires the accounts session-identity HTTP interface and its own PostgreSQL database. There are no cross-service model imports or database foreign keys.

Direct HTTP integration: forward only the browser session cookie to the configured accounts service; a failed identity lookup returns 503 and never grants access. Applications record UUIDs, names, phones, plans and submission timestamps. One application is allowed per account. Approval state will belong to the approval component; rejection and reapplication rules will be defined there.

Local demo: sign in on localhost:8000, then open localhost:8001/registration/apply/. Cookies are shared across localhost ports. Production requires the planned same-origin gateway. Keep the same localhost hostname on both services. Admins can inspect /registration/api/v1/applications/.

Limitations: public account sign-up is not implemented; create demo member accounts with the private accounts interface or Django admin first. The registration list is not yet filtered by approval outcome. Approval integration, notifications and gateway are pending. This step does not implement teammate components.

Tests:

```bash
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only .venv/bin/python services/registration/manage.py test registration
```

The tests create and migrate an isolated test database automatically. To prepare the local development database, replace `test registration` with `migrate`. Tests cover input validation, duplicate submissions, role checks, failed identity lookup and CSRF. Verified with Django 5.2.20: accounts 7 tests passed; registration 3 tests passed. Both `makemigrations --check --dry-run` checks passed. Tests used isolated SQLite databases and a mocked accounts HTTP adapter. PostgreSQL, Docker execution and live cross-service integration remain untested. WhiteNoise reports missing collected static directories during local tests; container builds run collectstatic.
