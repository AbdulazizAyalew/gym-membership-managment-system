from datetime import timedelta

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.utils import timezone


@receiver(user_logged_in, dispatch_uid="accounts.set_session_deadline")
def set_session_deadline(sender, request, **kwargs):
    if request is not None:
        # Set an absolute deadline for every Django sign-in, including sign-up.
        request.session.set_expiry(timezone.now() + timedelta(seconds=settings.SESSION_COOKIE_AGE))
