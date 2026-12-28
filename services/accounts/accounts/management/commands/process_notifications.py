import logging
import signal
from threading import Event

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from ...notification_email import send_pending
from ...notification_events import collect_events


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Collect gym events and send due notification emails. Runs one batch by default."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Repeat every 30 seconds.")
        parser.add_argument("--email-only", action="store_true", help="Skip event collection.")
        parser.add_argument("--retry-failed", action="store_true", help="Retry failed emails immediately.")

    def handle(self, *args, **options):
        stopping = Event()
        previous_handlers = {}
        if options["watch"]:
            def stop_worker(_signal, _frame):
                stopping.set()

            for signum in (signal.SIGTERM, signal.SIGINT):
                previous_handlers[signum] = signal.signal(signum, stop_worker)

        try:
            while not stopping.is_set():
                close_old_connections()
                collected = 0
                if not options["email_only"]:
                    for source in ("registration", "approval"):
                        if stopping.is_set():
                            return
                        try:
                            collected += collect_events(source)
                        except Exception:
                            logger.exception("Could not collect %s events", source)
                if stopping.is_set():
                    return
                sent = send_pending(retry_failed=options["retry_failed"])
                if sent or collected or not options["watch"]:
                    self.stdout.write(f"Collected {collected} events, sent {sent} emails.")
                if not options["watch"]:
                    return
                stopping.wait(30)
        finally:
            for signum, handler in previous_handlers.items():
                signal.signal(signum, handler)
