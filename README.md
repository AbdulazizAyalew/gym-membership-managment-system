# Gym Membership Management System

SWEG5107, Group 1, P6. 

## Accounts, local development

Use Python 3.12 or newer. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r services/accounts/requirements.txt
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only .venv/bin/python services/accounts/manage.py migrate
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only .venv/bin/python services/accounts/manage.py createsuperuser
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only .venv/bin/python services/accounts/manage.py runserver 127.0.0.1:8000
```

Open `/login/`. `createsuperuser` creates an admin role. Member accounts are created only through the service-only registration interface; there is no public user-creation endpoint. SQLite is a local convenience; Docker configuration uses PostgreSQL.

For the accounts tests:

```bash
DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only .venv/bin/python services/accounts/manage.py test accounts
```

The service accepts `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD` and `ACCOUNTS_SERVICE_KEY`. Set secrets in the environment; never commit `.env` or real keys. The internal user-creation endpoint is disabled until `ACCOUNTS_SERVICE_KEY` is configured. The API uses Django's session cookie and CSRF protection; future browser calls should use a same-origin gateway. The internal user-creation route must remain private to the service network.

## Containers

`docker compose up --build` builds the accounts image and starts accounts with PostgreSQL. A development secret and internal key must be supplied in a local `.env`, based on `.env.example`. Later component images and the dedicated notifications service will be added at their respective steps.

## Component boundaries

See [accounts interface](docs/accounts.md) and [OpenAPI contract](contracts/accounts.openapi.yaml). Other components must call the provided HTTP interface and store account IDs rather than importing accounts models or reading its tables. The accounts service requires PostgreSQL and no other business component.

Approval component: see docs/approval.md for code explanations, policies, test commands and unfinished integration.
