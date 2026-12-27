import logging
import os
from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.utils import timezone
from .adapters import adapter_for, receipt_problem
from .models import Payment

logger = logging.getLogger("django.payments")


class InvalidPayment(Exception):
    pass


class VerificationNotConfirmed(InvalidPayment):
    def __init__(self, reason):
        self.reason = reason
        super().__init__("Payment verification did not match the stored order")


def plan_prices():
    # Demo fees, in ETB. The server owns the amount, never a browser field.
    try:
        return {"monthly": Decimal(os.getenv("FEE_MONTHLY", "500.00")),
                "quarterly": Decimal(os.getenv("FEE_QUARTERLY", "1400.00")),
                "yearly": Decimal(os.getenv("FEE_YEARLY", "5000.00"))}
    except InvalidOperation as exc:
        raise InvalidPayment("Invalid configured fee") from exc

def outstanding_payment(account_id, membership, purpose):
    orders = Payment.objects.filter(
        account_id=account_id, application_id=membership["application_id"], purpose=purpose,
    ).exclude(id__in=membership.get("used_payment_ids", ()))
    # A confirmed payment takes priority over older duplicate pending orders.
    return orders.order_by("-status", "-created_at").first()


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
    outstanding = outstanding_payment(account_id, membership, purpose)
    if outstanding:
        return outstanding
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
    reason = receipt_problem(payment, receipt)
    if reason:
        if reason == "amount":
            try:
                reported_amount = Decimal(str(receipt.get("amount")))
            except (InvalidOperation, ValueError, TypeError):
                reported_amount = None
            logger.warning(
                "Payment verification not confirmed: order=%s provider=%s api=%s reason=amount "
                "expected=%s reported=%s currency=%s service_fee=%s",
                payment.id, payment.provider, payment.provider_api, payment.amount,
                reported_amount if reported_amount is not None and reported_amount.is_finite() else "invalid",
                payment.currency, receipt.get("service_fee"),
            )
        else:
            logger.warning("Payment verification not confirmed: order=%s provider=%s reason=%s",
                           payment.id, payment.provider, reason)
        raise VerificationNotConfirmed(reason)
    payment.status = "verified"
    payment.verified_at = timezone.now()
    payment.save(update_fields=["status", "verified_at"])
    return payment
