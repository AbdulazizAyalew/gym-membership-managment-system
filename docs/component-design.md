# Gym membership component design

![Whole-system UML component diagram](component-diagram.svg)

The [PlantUML source](component-diagram.puml) contains three UML views of FitPass. A ball denotes a provided interface. A dashed dependency denotes a required interface. A square on a boundary denotes a port. Repeated component labels refer to the same component across contract slices. The data view identifies the shared Accounts store. All eight application components have distinct image builds. PostgreSQL, Mailpit and the gateway are supporting containers. Chapa is external.

## Responsibilities and interfaces

| Component | Responsibility | Provides | Requires |
| --- | --- | --- | --- |
| Accounts | Session, identity, roles and inbox access | [Authentication and identity](../contracts/accounts.openapi.yaml), role-scoped notification pages | Accounts PostgreSQL database |
| Registration | Accept and store membership applications | [Application submission and lookup](../contracts/registration.openapi.yaml), [submission event feed](../contracts/notifications.openapi.yaml) | Accounts session identity, Payments plan prices, Registration database |
| Approval | Review applications, activate and maintain memberships, issue QR codes | [Membership status, admin reports, and QR eligibility](../contracts/approval.openapi.yaml), [membership event feed](../contracts/notifications.openapi.yaml) | Accounts identity, Registration application lookup, Payments verified orders, Approval database |
| Payments | Initialize checkout and verify transactions | [Plans, checkout, and verified-payment lookup](../contracts/payments.openapi.json) | Accounts identity, Approval membership eligibility, mock or Chapa adapter, Payments database |
| Notifications | Collect events and deliver queued email | Inbox entries and delivery status via the Accounts store, email through SMTP | [Registration and Approval event feeds](../contracts/notifications.openapi.yaml), Accounts inbox/queue, SMTP |
| Attendance | QR check-in, checkout, visit history and occupancy | Attendance pages, [occupancy API](../contracts/accounts.openapi.yaml), local accepted-visit query for Reports | Accounts role and session, Approval QR eligibility, Accounts attendance storage |
| Reports | Filter memberships, export PDF and display the usage heat map | Admin membership and verified-fee reports with PDF export | Accounts admin session, Approval membership listing, Payments fee-summary API, local attendance records |
| Issues | Accept equipment and website issues and recommendations | Member submission and history, admin review and status changes | Accounts identity and issue storage, local notification queue for admin alerts |

The pages above use server-rendered forms where appropriate. Formal OpenAPI
contracts describe the HTTP interfaces used across components. The worker's
feeds use HTTP polling rather than a message broker; they are documented in
OpenAPI, with acknowledgement, retry and scheduled eligibility semantics in
the [feed notes](../contracts/notifications.md).

## Composition and integration

- **Sequential workflow:** Registration precedes admin review. Payment
  verification precedes activation, and active membership enables check-in.
- **Hierarchical composition:** Accounts owns authentication and shared workspace storage. Attendance, Reports, and Issues run their own HTTP containers and reuse Accounts sessions and role checks. The inbox UI stays in Accounts; Notifications handles background delivery in its own container.
- **Direct integration:** Web services call named HTTP interfaces. For
  example, Approval retrieves a verified order from Payments before activation.
- **Event-driven notifications through polling:** Registration and Approval
  keep durable events. The worker collects them, commits inbox entries, and
  acknowledges them. Email is retried independently. Stable event IDs make
  replay safe, so submitting an application does not depend on SMTP being up.

## Reuse and selection

| Reused option | Fit and compatibility | Cost, maintenance and trade-off |
| --- | --- | --- |
| Django authentication and sessions | Provides the project's user model integration and browser session handling. Works with the existing ORM and templates. | Open-source and already in the stack. Reusing it avoids maintaining custom password and session code. Each separate service still checks identity with Accounts. |
| Chapa hosted checkout | Supports a hosted ETB test flow and server-side transaction verification. It sits behind a provider adapter. | The demo can use the mock provider without credentials. Chapa provides the hosted UI; its network and response format introduce an external dependency. |
| QR encoding and browser decoding | Existing QR libraries generate and scan the member token. Approval still makes the eligibility decision. | Reuses a standard format. Camera permission is a usability constraint, and the scanner also accepts a code from an external reader. |

Map these selection factors to the exact terminology in your Chapter 5 notes
when preparing the presentation. See the [citation ledger](citation-ledger.md)
for attribution.

## Packaging and verification

Accounts, Registration, Approval, Payments, Notifications, Attendance, Reports, and Issues each have a named image build. See
`compose.yaml` and `compose.dev.yaml`. The Notifications image uses
`services/accounts/Dockerfile.notifications`. It packages the existing shared
Django code but runs the worker command instead of a web server.
Attendance, Reports and Issues use separate targets in `services/accounts/Dockerfile` and are routed by Nginx through the existing browser port 8000. The images reuse the same source tree, while route boundaries keep each workspace inside its assigned container. Accounts runs migrations for the shared database. Existing page and form URLs are routed to the owning container.

```sh
./dev up --build
./dev test accounts
./dev test registration
./dev test approval
./dev test payments
```

The Accounts suite includes Attendance, Reports, Issues and Notifications.
For an integration run, use a local Python environment with the service and
development dependencies installed, then run `python scripts/test_browser_flow.py`.
It starts seven isolated HTTP processes and checks the member workflow through
activation and attendance, plus notification delivery and retry. The smaller
`python scripts/test_payment_contract.py` checks the Payments-to-Approval interface.
These are the verification procedures; successful runs should be recorded
separately from the existence of the tests.

Each application component has its own image and container. Attendance,
Reports, and Issues share the Accounts database intentionally; their runtime
separation does not imply separate data ownership. Four PostgreSQL containers, Mailpit, and the gateway are support infrastructure, bringing the full development stack to 14 containers.

## Chapter 1 component definition

Chapter 1, slide 11, describes a component as a unit of composition with
contractually specified interfaces, independent deployment or delivery and
configuration, and the ability for third parties to compose it. The slide also
calls for a clearly identifiable, cohesive function, documentation, and a
defined reuse status. Separate containers address deployment packaging. The
interface and storage choices determine how independently a component can be
composed or replaced.

| Component | Assessment against Chapter 1 |
| --- | --- |
| Accounts | Cohesive identity and role boundary. The HTTP identity contract makes it composable with the client services. Workspace applications additionally depend on its session schema and user model, so replacing Accounts for those applications requires preserving those dependencies. |
| Registration | Cohesive application intake with its own store, a provided application API and an event feed. Reusable by a compatible membership frontend or approval component implementing the required identity and pricing contracts. |
| Approval | Cohesive membership review and lifecycle boundary with its own store and explicit lookup, eligibility and event interfaces. Membership rules are gym-specific, and another client can compose the provided interfaces. |
| Payments | Cohesive checkout and verification service with its own store and REST contract. Provider selection is configurable through a mock or Chapa adapter. A different caller must implement the membership and identity interfaces the service expects. |
| Notifications | Cohesive delivery worker with documented required feeds and configurable SMTP. Inbox output and acknowledgements use defined feeds and a shared Accounts inbox schema. Third-party reuse or replacement requires compatibility with that schema. |
| Attendance | Cohesive visit and occupancy service with a documented occupancy API. It runs independently as a process, while its visit records, sessions and user relationships depend on the shared schema. |
| Reports | Cohesive, read-only feature that provides a filtered HTML report and PDF export. Membership input uses the Approval API. Attendance input and admin sessions depend on shared tables, limiting independent reuse. |
| Issues | Cohesive issue submission and review feature with documented browser actions. Its persistence, identity and alert production depend on the shared Accounts schema, limiting independent reuse. |

Registration, Approval and Payments have the clearest third-party composition
boundaries. Accounts has a documented identity API. Attendance, Reports, Issues
and Notifications are independently packaged but only partially decoupled.
Their shared database accesses should be treated as implementation dependencies
when assessing the lecture's self-contained and replaceable characteristics.

## GitHub Actions evidence

The [CI workflow](../.github/workflows/ci.yml) runs on pushes and pull requests.
It runs the four Django test suites, the Payments–Approval contract test, and
the multi-service HTTP test with a local SMTP receiver. A separate job builds
and starts the eight packaged components with mock payments, then checks the
gateway routes. For the presentation, open the GitHub **Actions** tab and show
a successful run for the exact commit being demonstrated. The presence of the
workflow alone is not evidence of a passing run.
