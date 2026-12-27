# Build the in-app notification inbox and renewal reminders

**Owner:** Abdulaziz MohammedSani

Members need a reliable way to see application decisions, membership changes and renewal reminders. Admins have a separate inbox UI; agree which events should appear there before wiring admin delivery.

- [ ] Deliver an inbox message after approval, rejection, activation and other membership status changes. Start from the persisted Approval events described in `contracts/approval-required-interfaces.md` and agree on a transport with the Approval owner.
- [ ] Make event processing safe to retry. Deduplicate on the stable event ID and recipient as appropriate.
- [ ] Send reminders at seven days and one day before expiry. Deduplicate by membership, expiry date and reminder offset. Ignore old scheduled reminders if the expiry date changes or the membership is no longer eligible.
- [ ] List only the signed-in member’s messages, newest first. Include the message title, body, timestamp and read state. Wire individual and bulk mark-as-read actions to authenticated, idempotent writes.
- [ ] Handle an empty inbox and service errors separately. Verify that one member cannot read or change another member’s messages.

**UI handoff:** `/workspace/notifications/` → `services/accounts/templates/workspace/notifications.html`. Replace the inbox placeholder with message rows and enable reading controls only with working actions. Keep the account session as the browser entry point. Scope admin and member inbox reads and mutations to the current authorized recipient.
