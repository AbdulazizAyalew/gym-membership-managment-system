"""Build the membership onboarding steps from recorded application states."""


def membership_steps(*, application_submitted=False, membership=None, payment_verified=False, payment_status_unavailable=False):
    labels = ("Apply", "Admin review", "Payment", "Activation")
    if membership is None:
        states = ("done", "current", "upcoming", "upcoming") if application_submitted else (
            "current", "upcoming", "upcoming", "upcoming",
        )
    elif membership.status == "rejected":
        states = ("done", "stopped", "upcoming", "upcoming")
    elif membership.status == "awaiting_payment":
        if payment_verified:
            states = ("done", "done", "done", "current")
        else:
            payment_state = "unavailable" if payment_status_unavailable else "current"
            states = ("done", "done", payment_state, "upcoming")
    elif membership.status == "exited" and membership.expires_on is None:
        states = ("done", "done", "stopped", "upcoming")
    else:
        # Activation is an onboarding milestone, even if entry later expires or is suspended.
        states = ("done", "done", "done", "done")

    return [{"label": label, "state": state} for label, state in zip(labels, states)]
