import os
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.utils import timezone
from .adapters import adapter_for, receipt_matches
from .models import Payment

class InvalidPayment(Exception):
    pass

def plan_prices():
    # Demo fees, in ETB. The server owns the amount, never a browser field.
    try:
        return {"monthly": Decimal(os.getenv("FEE_MONTHLY", "500.00")),
                "quarterly": Decimal(os.getenv("FEE_QUARTERLY", "1400.00")),
                "yearly": Decimal(os.getenv("FEE_YEARLY", "5000.00"))}
    except InvalidOperation as exc:
        raise InvalidPayment("Invalid configured fee") from exc

@transaction.atomic
def create_payment(user, membership, purpose, request_id):
    if purpose not in ("initial", "renewal"):
        raise InvalidPayment("Unknown payment purpose")
    account_id = str(user["id"])
    if membership.get("account_id") != account_id:
        raise InvalidPayment("Membership belongs to another account")
    existing = Payment.objects.filter(account_id=account_id, request_id=request_id).first()
    if existing:
        if str(existing.application_id) != membership["application_id"] or existing.purpose != purpose or existing.plan != membership["plan"]:
            raise InvalidPayment("Request ID already used for different input")
        return existing
    allowed_status = "awaiting_payment" if purpose == "initial" else "active"
    if membership.get("status") != allowed_status:
        raise InvalidPayment("Membership cannot accept this payment")
    plan = membership.get("plan")
    if plan not in plan_prices():
        raise InvalidPayment("Unknown membership plan")
    amount = plan_prices()[plan]
    if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal("0.01")) or amount > Decimal("9999999999.99"):
        raise InvalidPayment("Invalid configured fee")
    provider = os.getenv("PAYMENT_PROVIDER", "mock")
    if provider not in ("mock", "chapa"):
        raise InvalidPayment("Unknown provider")
    return Payment.objects.create(account_id=account_id, application_id=membership["application_id"],
        request_id=request_id, plan=plan, purpose=purpose, amount=amount, provider=provider,
        provider_api="v2" if os.getenv("CHAPA_TEST_SECRET_KEY", "").upper().startswith("CHAPA_TEST_") else "v1")

@transaction.atomic
def start_payment(payment_id, customer):
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    if payment.status != "verified" and not payment.checkout_url:
        payment.checkout_url = adapter_for(payment.provider, payment.provider_api).start(payment, customer)
        payment.save(update_fields=["checkout_url"])
    return payment

@transaction.atomic
def verify_payment(payment_id):
    payment = Payment.objects.select_for_update().get(pk=payment_id)
    if payment.status == "verified":
        return payment
    receipt = adapter_for(payment.provider, payment.provider_api).verify(payment)
    if not receipt_matches(payment, receipt):
        raise InvalidPayment("Payment is pending, failed or does not match the stored order")
    payment.status = "verified"
    payment.verified_at = timezone.now()
    payment.save(update_fields=["status", "verified_at"])
    return payment
