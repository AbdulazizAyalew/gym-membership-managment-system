# Contributing

Create a branch for your component and run its tests before opening a pull request. You can test any service without starting the others. The tests use SQLite and mock calls to other services.

| Component | Where to work | Local port |
| --- | --- | --- |
| Accounts and sessions | `services/accounts/accounts/` | 8000 |
| Registration | `services/registration/registration/` | 8001 |
| Approval | `services/approval/approval/` | 8002 |
| Payments | `services/payments/payments/` | 8003 |

The [workspaces](ui.md) share the Accounts session. Work in the component's own Python module and template. Attendance, Issues and Notifications use Accounts storage. Reports still needs its API implementation.

- [Notifications](issues/notifications.md) → `accounts/workspace/notifications.py` and `templates/workspace/notifications.html` within Accounts. The worker uses the [Registration and Approval feeds](../contracts/notifications.md).
- [Reports](issues/reports.md) → `accounts/workspace/reports.py` and `templates/workspace/reports.html` within Accounts.
- [Attendance](issues/attendance.md) → `accounts/workspace/attendance.py` and `templates/workspace/attendance.html` within Accounts.
- [Issues and equipment follow-up](issues/equipment-maintenance.md) → `accounts/workspace/issues.py` and `templates/workspace/issues.html` within Accounts.

Agree on changes to shared payloads in [contracts/](../contracts/) and mock those calls while developing. Each service owns its tables. Use the published HTTP interfaces for another service’s data. Coordinate edits to shared navigation or Accounts migrations with the relevant owner.

## Development commands

- `./dev up` runs the full stack. `./dev up payments` starts Payments and the Accounts sign-in dependency. Approval lookups in Payments need Approval running, so use the full stack to test checkout.
- `./dev test accounts accounts.test_workspace` runs just the selected test module. The equivalent test command for another service starts no databases or upstream services.
- Run `./dev up --build` after changing dependencies. Plain `./dev up` reuses existing images and builds services whose images are missing. Startup applies existing migrations. For an already running service, apply new migrations with `./dev migrate accounts` (or the service you changed). Use a local virtual environment to generate migrations. The development source mounts are read-only inside Docker.
- Edit `ui/base.html` for shared navigation and styles. Development reads it directly. Run `python scripts/sync_ui.py` before committing shared template changes so the plain Docker images pick them up.
- Plain `docker compose up --build -d` still runs the stack with Gunicorn. The auto-reload tooling is only enabled through `./dev`.

If Docker is unavailable, install a service’s `requirements.txt` in a virtual environment and set `DATABASE_ENGINE=sqlite DJANGO_SECRET_KEY=local-development-only DJANGO_DEBUG=true`. Run `python services/<service>/manage.py test` for isolated tests.


## Check PyPI access from Docker

If pip reports `from versions: none` after the Python image has downloaded,
check package index access from a container:

```sh
docker run --rm python:3.12-slim python -m pip --timeout 15 --retries 1 index versions Django --index-url https://pypi.org/simple
```

If it lists Django versions, retry `./dev up`. If it reports a network or
certificate error, check your Docker DNS or proxy configuration, or try a
different connection. Docker Hub serves images and PyPI serves Python packages,
so successful access to one does not confirm access to the other.

If your team has an approved HTTPS PyPI mirror that works from Docker, set
`GYM_PIP_INDEX_URL` in `.env` and rerun `./dev up`. Use a URL without
credentials because it is passed as a Docker build argument.
