"""Both adapters provide the same two operations: start and verify."""
import json
import os
from decimal import Decimal, InvalidOperation
from typing import Protocol
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

class ProviderUnavailable(Exception):
    pass

class PaymentAdapter(Protocol):
    def start(self, payment, customer): ...
    def verify(self, payment): ...

class MockAdapter:
    def start(self, payment, customer):
        return f"/payments/orders/{payment.id}/"

    def verify(self, payment):
        return {"paid": payment.mock_paid, "reference": payment.reference,
                "amount": str(payment.amount), "currency": payment.currency, "mode": "test"}

class ChapaTestAdapter:
    def __init__(self):
        self.key = os.getenv("CHAPA_TEST_SECRET_KEY", "")
        # This project deliberately cannot accept a live secret key.
        if not self.key.startswith("CHASECK_TEST-"):
            raise ProviderUnavailable("A Chapa v1 test secret key is required")

    def call(self, path, payload=None):
        request = Request("https://api.chapa.co/v1/transaction/" + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=10) as response:
                result = json.load(response)
            if not isinstance(result, dict) or result.get("status") != "success" or not isinstance(result.get("data"), dict):
                raise ProviderUnavailable("Provider did not confirm the request")
            return result["data"]
        except (URLError, TimeoutError, ValueError) as exc:
            raise ProviderUnavailable("Provider request failed") from exc

    def start(self, payment, customer):
        base = os.getenv("PAYMENTS_PUBLIC_URL", "http://localhost:8003").rstrip("/")
        names = customer["full_name"].split(maxsplit=1)
        data = self.call("initialize", {"amount": str(payment.amount), "currency": payment.currency,
            "email": customer["email"], "first_name": names[0], "last_name": names[-1],
            "tx_ref": payment.reference,
            "return_url": f"{base}/payments/orders/{payment.id}/"})
        checkout = data.get("checkout_url", "")
        parsed = urlparse(checkout)
        if parsed.scheme != "https" or parsed.hostname != "checkout.chapa.co" or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise ProviderUnavailable("Unexpected checkout URL")
        return checkout

    def verify(self, payment):
        data = self.call("verify/" + payment.reference)
        return {"paid": data.get("status") == "success", "reference": data.get("tx_ref"),
                "amount": data.get("amount"), "currency": data.get("currency"), "mode": data.get("mode")}

class ChapaV2TestAdapter:
    def __init__(self):
        self.key = os.getenv("CHAPA_TEST_SECRET_KEY", "")
        if not self.key.upper().startswith("CHAPA_TEST_"):
            raise ProviderUnavailable("A Chapa v2 private test key is required")

    def call(self, path, payload=None, idempotency_key=None):
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        request = Request("https://api.chapa.global/v2/payments/" + path,
            data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
        try:
            with urlopen(request, timeout=15) as response:
                result = json.load(response)
            if not isinstance(result, dict) or result.get("status") != "success" or not isinstance(result.get("data"), dict):
                raise ProviderUnavailable("Chapa did not confirm the request")
            return result["data"]
        except (URLError, TimeoutError, ValueError) as exc:
            raise ProviderUnavailable("Chapa request failed") from exc

    def start(self, payment, customer):
        names = customer["full_name"].split(maxsplit=1)
        payload = {"amount": int(payment.amount * 100), "currency": payment.currency,
            "merchant_reference": payment.merchant_reference,
            "customer": {"email": customer["email"], "first_name": names[0], "last_name": names[-1]}}
        # v2 requires HTTPS return URLs. Local checkout can be verified manually.
        base = os.getenv("PAYMENTS_PUBLIC_URL", "").rstrip("/")
        if base.startswith("https://"):
            payload["return_url"] = f"{base}/payments/orders/{payment.id}/"
        data = self.call("hosted", payload, idempotency_key=str(payment.id))
        checkout = data.get("checkout_url", "")
        parsed = urlparse(checkout)
        # Use Chapa's returned URL, never manufacture a checkout session URL.
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or not (host == "chapa.global" or host.endswith(".chapa.global"))
                or parsed.username or parsed.password or parsed.port not in (None, 443)):
            raise ProviderUnavailable("Unexpected Chapa checkout URL")
        return checkout

    def verify(self, payment):
        data = self.call(payment.merchant_reference + "/verify")
        try:
            cents = Decimal(str(data.get("amount")))
            if not cents.is_finite() or cents != cents.to_integral_value():
                raise ProviderUnavailable("Invalid provider amount")
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ProviderUnavailable("Invalid provider amount") from exc
        expected_cents = payment.amount * 100
        # Some hosted receipts include the customer-paid service fee in the total.
        # Reconcile the gross amount only when Chapa itemizes the exact difference.
        try:
            fee_cents = Decimal(str(data.get("service_fee")))
            if not fee_cents.is_finite() or fee_cents < 0 or fee_cents != fee_cents.to_integral_value():
                fee_cents = None
        except (InvalidOperation, ValueError, TypeError):
            fee_cents = None
        order_cents = cents
        if cents != expected_cents and fee_cents and cents - fee_cents == expected_cents:
            order_cents = expected_cents
        return {"paid": data.get("status") == "SUCCESS",
            "reference": payment.reference if data.get("merchant_reference") == payment.merchant_reference else None,
            "amount": str(order_cents / 100), "currency": data.get("currency"),
            "service_fee": str(fee_cents / 100) if fee_cents is not None else None,
            # v2 verification may omit mode; authentication uses a test-only key.
            "mode": data.get("mode", "test")}


def adapter_for(name, api_version=None):
    if name == "mock":
        return MockAdapter()
    if name == "chapa":
        version = api_version or ("v2" if os.getenv("CHAPA_TEST_SECRET_KEY", "").upper().startswith("CHAPA_TEST_") else "v1")
        return ChapaV2TestAdapter() if version == "v2" else ChapaTestAdapter()
    raise ProviderUnavailable("Unknown provider")

def receipt_problem(payment, receipt):
    if receipt.get("paid") is not True:
        return "not_confirmed"
    if receipt.get("reference") != payment.reference:
        return "reference"
    if receipt.get("currency") != payment.currency:
        return "currency"
    if receipt.get("mode") != "test":
        return "mode"
    try:
        if Decimal(str(receipt.get("amount"))) == payment.amount:
            return None
    except (InvalidOperation, ValueError, TypeError):
        pass
    return "amount"


def receipt_matches(payment, receipt):
    return receipt_problem(payment, receipt) is None
