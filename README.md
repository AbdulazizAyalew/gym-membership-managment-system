# Gym Membership Management System

A component-based Django app for SWEG5107, Group 1. Members apply for a plan, pay membership fees, show a QR code at check-in, and submit issues or recommendations. Admins review applications, activate memberships, record visits, and manage incoming reports.

## FitPass project documentation

The [final report (PDF)](docs/final/FitPass_Final_Report.pdf) covers the eight components, their interfaces, the membership workflow, deployment and test results. The [UML diagrams (PDF)](docs/final/FitPass_UML_Diagrams.pdf) show all 11 diagrams at full size.

[Editable report (Word)](docs/final/FitPass_Final_Report.docx) · [Editable diagrams (ZIP)](docs/final/FitPass_UML_Diagrams.zip)

## Quick start

With Docker running and Docker Compose installed, run these commands from the project folder:

```sh
./dev up
./dev admin
```

Open [localhost:8000](http://localhost:8000/). Use **Join the gym** to create a member account, or sign in with the admin account you created. The first run creates a local `.env` if needed, builds the containers, and applies database migrations. Development mode is configured to refresh the browser as you save changes.

## Try the membership flow

1. Sign up as a member. The app opens the application form, where you can choose a plan and submit. You can reopen it later from **Profile → Application**.
2. In a private window or separate browser profile, sign in as an admin. Open **Manage members** and approve the application.
3. Back in the member window, open **Payments** and complete a mock payment. The default mock provider needs no Chapa account or credentials.
4. As an admin, use the verified payment to activate the membership. The member can then display or download their QR code from **Attendance**.
5. As an admin, open **Attendance** and scan the QR code to check the member in. The member checks out from their own **Attendance** page.
6. Open **Notifications** in each window. Within a worker cycle (normally 30 seconds), admins see the submission and decision, and the member sees the decision and activation. Check the email copies in [Mailpit](http://localhost:8025/). The local stack keeps mail on your computer.

Accounts manages one shared browser session across the web components. Use `localhost` throughout the flow, since a cookie set for `localhost` is separate from one set for `127.0.0.1`. Sessions expire after 12 hours by default, and signing out ends the session across the app.

## Components and team workflow

| Service | Owns | Local port | Folder |
| --- | --- | --- | --- |
| Accounts | Sign-in, sessions, member and admin roles | 8000 | [services/accounts](services/accounts/) |
| Registration | Membership applications | 8001 | [services/registration](services/registration/) |
| Approval | Application decisions, membership status, and membership QR codes | 8002 | [services/approval](services/approval/) |
| Payments | Fees, payment orders, and payment verification | 8003 | [services/payments](services/payments/) |
| Attendance | QR check-in, checkout, and occupancy | 8000 via gateway | [Attendance](services/accounts/accounts/workspace/attendance.py) |
| Reports | Membership reports, PDF export, and the heat map | 8000 via gateway | [Reports](services/accounts/accounts/workspace/reports.py) |
| Issues | Issue submission and status tracking | 8000 via gateway | [Issues](services/accounts/accounts/workspace/issues.py) |
| Notifications | Event collection and email delivery | Worker | [Notifications](docs/issues/notifications.md) |

Each of the eight components runs in a separate container. The gateway routes Attendance, Reports, and Issues from port 8000 to their own services, keeping browser requests on the same origin. These three services share the Accounts database and session. The notification worker writes to the Accounts inbox. After upgrading an existing stack, run `./dev up --build` to build the new images.

Use a branch for your component. Start just your service while developing and use its isolated SQLite tests to work without a running stack. The core web services communicate through [documented HTTP contracts](contracts/). Accounts also owns the PostgreSQL tables shared with the workspace containers and notification worker. Run the full stack when testing a flow that crosses components.

| Task | Command |
| --- | --- |
| Start just Payments and its sign-in dependency | `./dev up payments` |
| Run Payments tests without starting other services | `./dev test payments` |
| Test session expiry and sign-out | `./dev test accounts accounts.test_sessions` |
| Apply new migrations to Accounts while it is running | `./dev migrate accounts` |
| Follow the logs for one service | `./dev logs payments` |
| Stop the stack and keep local database data | `./dev down` |

## If something goes wrong

- **A page says a service is unavailable.** Run `./dev up` to start the full stack, then check `./dev logs accounts` or the logs for the affected service. A focused Payments run supports sign-in but still needs Approval for checkout.
- **Docker fails while fetching an image.** Try `docker pull python:3.12-slim` and `docker pull postgres:17` to check whether Docker can reach the registry.
- **The image downloads but pip reports `from versions: none`.** Check [PyPI access from Docker](docs/contributing.md#check-pypi-access-from-docker).
- **Changes aren’t showing.** Check that you started with `./dev up`. The plain Compose stack runs Gunicorn and needs a rebuild to pick up source changes.

Keep `.env` local and use [.env.example](.env.example) as the configuration reference.

For the assignment walkthrough, see the [component design and UML diagram](docs/component-design.md).
