# Accounts component (implemented)

**Responsibility:** own passwords, login sessions, account identifiers and the admin/member role. Membership approval and suspension are separate business states; they do not change the login role.

**Provided interfaces:** `/login/` and `/logout/` are browser form endpoints; `/api/v1/auth/me/` reports the signed-in account. `/internal/v1/members/` creates only member accounts, and `/internal/v1/users/{user_id}/` returns an identity. These private endpoints require `X-Service-Key`. Full request/response shapes are in `contracts/accounts.openapi.yaml`.

**Required interface:** PostgreSQL persistence (Django ORM). Local SQLite is only for quick development and isolated tests. This component has no dependency on another business component.

**Boundary rule:** other services use UUIDs and these HTTP endpoints. They must not import `accounts.models` or read its database. Registration will call the create-member interface after validating an application. In local development the services use different ports on the same browser hostname. Use localhost for the entire flow so each service receives the same session cookie. Service keys belong only in server-side environment variables.

**Reuse:** Django's authentication framework provides password hashing, sessions, login/logout and CSRF protection. We chose it because it handles established authentication behavior and fits the selected Django stack. WhiteNoise serves collected static files from the web image; psycopg is the PostgreSQL driver; Gunicorn serves WSGI. Record their versions in the team's final citation list.

**Composition and integration:** hierarchical composition at deployment (accounts is one independent service); direct, contract-bound HTTP calls for identity and account creation. Notifications will use a separate event-driven integration later.

**Current security limit:** `X-Service-Key` is a single shared service secret for the classroom demo. Protect private endpoints further with network isolation and rotate the key before any public deployment. Compose binds the accounts web port to localhost. Set `DJANGO_HTTPS=true` only behind an HTTPS proxy so secure cookies are enabled; deployment TLS and public gateway are not implemented yet.


## Browser session lifecycle

Accounts issues the database-backed `sessionid` cookie on sign-in or sign-up.
The session has a fixed lifetime of 12 hours by default. Set
`SESSION_COOKIE_AGE` in `.env` to change the lifetime in seconds for new sessions.
Other services validate the cookie through `GET /api/v1/auth/me/`. They do not
create their own login sessions. An expired or missing session sends browser
GET requests back to sign-in, with a return link to the requested page.
Sign out opens a confirmation on Accounts. Confirming submits a CSRF-protected POST from the Accounts origin and deletes the current session across all services. A service outage is shown separately from expiry.

Use `./dev test accounts accounts.test_sessions` to run the session lifecycle
tests. The HTTP flow in `scripts/test_browser_flow.py` exercises the same cookie
across services and checks logout.
