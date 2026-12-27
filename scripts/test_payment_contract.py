"""Check real payment output against the approval consumer in isolated databases.

Only the HTTP transport is replaced. Each service runs in its own Python process,
so neither component can import the other's models or Django configuration.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent


def run_code(folder, code, extra=None):
    environment = {**os.environ, "DATABASE_ENGINE": "sqlite",
                   "DJANGO_SECRET_KEY": "isolated-contract-test-only",
                   "DJANGO_SETTINGS_MODULE": "config.settings", **(extra or {})}
    result = subprocess.run([sys.executable, "-c", "import django; django.setup();\n" + code],
                            cwd=folder, env=environment, capture_output=True, text=True, check=True)
    return result.stdout.strip()


with tempfile.TemporaryDirectory(prefix="gym-contract-") as temporary:
    folders = {}
    for service in ("payments", "approval"):
        folder = Path(temporary) / service
        shutil.copytree(ROOT / "services" / service, folder,
                        ignore=shutil.ignore_patterns("*.sqlite3", "__pycache__", "staticfiles"))
        folders[service] = folder
        run_code(folder, "from django.core.management import call_command; call_command('migrate', verbosity=0)")

    payload = run_code(folders["payments"], '''
import json, uuid
from django.test import Client
from payments.services import create_payment, verify_payment
user = {"id": str(uuid.uuid4())}
membership = {"account_id": user["id"], "application_id": str(uuid.uuid4()), "plan": "monthly", "status": "awaiting_payment"}
payment = create_payment(user, membership, "initial", uuid.uuid4())
payment.mock_paid = True
payment.save()
verify_payment(payment.id)
response = Client().get(f"/payments/internal/v1/verified/{payment.id}/", HTTP_X_SERVICE_KEY="contract-test-only")
assert response.status_code == 200
print(json.dumps(response.json()))
''', {"PAYMENTS_SERVICE_KEY": "contract-test-only", "PAYMENT_PROVIDER": "mock"})
    # Pass only the provider's public response to the separate consumer process.
    run_code(folders["approval"], '''
import io, json, os, uuid
from unittest.mock import patch
from approval.clients import verified_payment
from approval.services import review, apply_payment
payload = json.loads(os.environ["CONTRACT_PAYLOAD"])
application = {"id": payload["application_id"], "account_id": payload["account_id"], "plan": payload["plan"], "full_name": "Contract Demo"}
membership = review(application, uuid.uuid4(), "approve")
with patch("approval.clients.urlopen") as transport:
    transport.return_value.__enter__.return_value = io.BytesIO(json.dumps(payload).encode())
    verified = verified_payment(payload["id"])
    assert transport.call_args.args[0].full_url.endswith(payload["id"] + "/")
    membership = apply_payment(membership.id, verified, "initial")
assert membership.status == "active"
assert membership.expires_on is not None
''', {"CONTRACT_PAYLOAD": payload, "PAYMENTS_URL": "http://payments:8000", "PAYMENTS_SERVICE_KEY": "contract-test-only"})
    print("PASS: payments verified response -> approval consumer -> active membership")
