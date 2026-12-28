import json
import os
import uuid
from decimal import Decimal
from unittest.mock import patch, MagicMock
from django.test import TestCase, Client
from . import services
from .adapters import ChapaTestAdapter, ProviderUnavailable, receipt_matches
from .models import Payment

class PaymentTests(TestCase):
    def setUp(self):
        self.user = {"id": str(uuid.uuid4()), "email": "member@example.test", "role": "member"}
        self.membership = {"account_id": self.user["id"], "application_id": str(uuid.uuid4()), "plan": "monthly", "status": "awaiting_payment", "full_name": "Demo Member"}
        self.client.cookies["sessionid"] = "test-session"

    @patch.dict(os.environ, {"PAYMENT_PROVIDER": "mock"})
    def order(self):
        return services.create_payment(self.user, self.membership, "initial", uuid.uuid4())

    @patch.dict(os.environ, {"PAYMENT_PROVIDER": "mock"})
    def test_server_price_and_request_replay(self):
        request_id = uuid.uuid4()
        payment = services.create_payment(self.user, self.membership, "initial", request_id)
        self.assertEqual(payment.amount, Decimal("500.00"))
        self.assertEqual(services.create_payment(self.user, self.membership, "initial", request_id).id, payment.id)
        with self.assertRaises(services.InvalidPayment):
            services.create_payment(self.user, self.membership, "renewal", request_id)
        self.assertEqual(Payment.objects.count(), 1)

    def test_membership_eligibility(self):
        for change in ({"account_id": str(uuid.uuid4())}, {"status": "rejected"}, {"plan": "unknown"}):
            with self.assertRaises(services.InvalidPayment):
                services.create_payment(self.user, {**self.membership, **change}, "initial", uuid.uuid4())

    def test_mock_requires_settlement_and_verify_is_idempotent(self):
        payment = self.order()
        with self.assertRaises(services.InvalidPayment):
            services.verify_payment(payment.id)
        payment.mock_paid = True
        payment.save()
        first = services.verify_payment(payment.id)
        second = services.verify_payment(payment.id)
        self.assertEqual(first.verified_at, second.verified_at)
        self.assertEqual(second.status, "verified")

    def test_receipt_must_match_all_order_fields(self):
        payment = self.order()
        receipt = {"paid": True, "reference": payment.reference, "amount": "500.00", "currency": "ETB", "mode": "test"}
        self.assertTrue(receipt_matches(payment, receipt))
        for field, wrong in [("paid", False), ("reference", "other"), ("amount", "1"), ("currency", "USD"), ("mode", "live"), ("amount", "NaN")]:
            self.assertFalse(receipt_matches(payment, {**receipt, field: wrong}))

    @patch.dict(os.environ, {"CHAPA_TEST_SECRET_KEY": "CHASECK-live-example"})
    def test_live_key_rejected(self):
        with self.assertRaises(ProviderUnavailable):
            ChapaTestAdapter()

    @patch.dict(os.environ, {"CHAPA_TEST_SECRET_KEY": "CHASECK_TEST-unit-test-only"})
    @patch("payments.adapters.urlopen")
    def test_chapa_verification_uses_server_reference(self, urlopen):
        payment = self.order()
        data = {"status": "success", "data": {"status": "success", "tx_ref": payment.reference, "amount": "500", "currency": "ETB", "mode": "test"}}
        urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(data).encode()
        receipt = ChapaTestAdapter().verify(payment)
        self.assertTrue(receipt_matches(payment, receipt))
        self.assertIn(payment.reference, urlopen.call_args.args[0].full_url)
        urlopen.side_effect = TimeoutError()
        with self.assertRaises(ProviderUnavailable):
            ChapaTestAdapter().verify(payment)

    @patch("payments.views.current_identity")
    def test_ownership_role_and_csrf(self, identity):
        payment = self.order()
        identity.return_value = {**self.user, "id": str(uuid.uuid4())}
        self.assertEqual(self.client.get(f"/payments/orders/{payment.id}/").status_code, 404)
        identity.return_value = {**self.user, "role": "admin"}
        self.assertEqual(self.client.get("/payments/").status_code, 403)
        identity.return_value = None
        self.assertEqual(self.client.get("/payments/").status_code, 401)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/payments/orders/", {}).status_code, 403)

    @patch.dict(os.environ, {"PAYMENTS_SERVICE_KEY": "unit-test-only"})
    def test_verified_interface_contract(self):
        payment = self.order()
        path = f"/payments/internal/v1/verified/{payment.id}/"
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.get(path, HTTP_X_SERVICE_KEY="unit-test-only").status_code, 404)
        payment.mock_paid = True
        payment.save()
        services.verify_payment(payment.id)
        response = self.client.get(path, HTTP_X_SERVICE_KEY="unit-test-only")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({key: response.json()[key] for key in ("id", "verified", "application_id", "account_id", "plan", "purpose")},
            {"id": str(payment.id), "verified": True, "application_id": self.membership["application_id"], "account_id": self.user["id"], "plan": "monthly", "purpose": "initial"})

    @patch.dict(os.environ, {"PAYMENT_PROVIDER": "mock"})
    @patch("payments.views.clients.own_membership")
    @patch("payments.views.current_identity")
    def test_member_mock_checkout_flow_and_chapa_mock_block(self, identity, membership):
        identity.return_value = self.user
        membership.return_value = self.membership
        response = self.client.post("/payments/orders/", {"purpose": "initial", "request_id": str(uuid.uuid4()), "amount": "0.01"})
        self.assertEqual(response.status_code, 302)
        payment = Payment.objects.get()
        self.assertEqual(payment.amount, Decimal("500.00"))
        self.assertEqual(self.client.post(f"/payments/orders/{payment.id}/start/").status_code, 302)
        self.assertEqual(self.client.post(f"/payments/orders/{payment.id}/mock-complete/").status_code, 302)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "verified")
        payment.provider = "chapa"
        payment.save()
        self.assertEqual(self.client.post(f"/payments/orders/{payment.id}/mock-complete/").status_code, 403)

    @patch.dict(os.environ, {"CHAPA_TEST_SECRET_KEY": "CHASECK_TEST-unit-test-only"})
    @patch("payments.adapters.ChapaTestAdapter.call")
    def test_chapa_checkout_url_validation(self, call):
        payment = self.order()
        call.return_value = {"checkout_url": "https://checkout.chapa.co/test-session"}
        self.assertEqual(ChapaTestAdapter().start(payment, {"email": self.user["email"], "full_name": "Demo Member"}), call.return_value["checkout_url"])
        self.assertEqual(call.call_args.args[1]["amount"], "500.00")
        for url in ("http://checkout.chapa.co/session", "https://example.test/session"):
            call.return_value = {"checkout_url": url}
            with self.assertRaises(ProviderUnavailable):
                ChapaTestAdapter().start(payment, {"email": self.user["email"], "full_name": "Demo Member"})

    @patch.dict(os.environ, {"PAYMENTS_SERVICE_KEY": "unit-test-only"})
    def test_admin_payment_selection_interface_is_private(self):
        payment = self.order()
        path = f"/payments/internal/v1/verified/?account_id={self.user['id']}"
        self.assertEqual(self.client.get(path).status_code, 403)
        payment.mock_paid = True
        payment.save()
        services.verify_payment(payment.id)
        response = self.client.get(path, HTTP_X_SERVICE_KEY="unit-test-only")
        self.assertEqual(response.json()["payments"][0]["id"], str(payment.id))
        other = self.client.get(f"/payments/internal/v1/verified/?account_id={uuid.uuid4()}", HTTP_X_SERVICE_KEY="unit-test-only")
        self.assertEqual(other.json()["payments"], [])

    @patch("payments.clients.urlopen")
    def test_no_membership_is_not_a_provider_outage(self, transport):
        from urllib.error import HTTPError
        from .clients import own_membership
        transport.side_effect = HTTPError("http://approval/", 404, "Not Found", {}, None)
        self.assertIsNone(own_membership("test-session"))

    @patch.dict(os.environ, {"FEE_MONTHLY": "777.00"})
    def test_public_plans_use_server_fee_configuration(self):
        response = self.client.get("/payments/api/v1/plans/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["plans"][0]["amount"], "777.00")
        self.assertEqual(len(response.json()["plans"]), 3)

    @patch.dict(os.environ, {"PAYMENT_PROVIDER": "chapa"})
    @patch("payments.services.adapter_for")
    @patch("payments.views.clients.own_membership")
    @patch("payments.views.current_identity")
    def test_chapa_checkout_uses_local_order_page_and_checks_existing_payment(self, identity, membership, adapter):
        identity.return_value = self.user
        membership.return_value = self.membership
        adapter.return_value.start.return_value = "https://checkout.chapa.co/unit-test"
        page = self.client.get("/payments/")
        self.assertContains(page, "Prepare Chapa checkout")
        self.assertNotContains(page, 'target="_blank"')
        self.assertNotContains(page, 'name="purpose"')
        response = self.client.post("/payments/orders/", {"checkout": "1", "request_id": str(uuid.uuid4())})
        self.assertEqual(response.status_code, 302)
        payment = Payment.objects.get()
        self.assertEqual(response.url, f"/payments/orders/{payment.id}/?checkout=1")
        self.assertEqual(payment.purpose, "initial")
        self.assertContains(self.client.get(response.url), "https://checkout.chapa.co/unit-test")
        adapter.return_value.verify.assert_not_called()
        self.assertContains(self.client.get("/payments/"), "Open existing payment")

        adapter.return_value.verify.return_value = {
            "paid": True, "reference": payment.reference, "amount": str(payment.amount),
            "currency": payment.currency, "mode": "test",
        }
        detail = self.client.get(f"/payments/orders/{payment.id}/")
        self.assertContains(detail, "Payment verified")
        payment.refresh_from_db()
        self.assertEqual(payment.status, "verified")
        page = self.client.get("/payments/")
        self.assertContains(page, "Payment received")
        self.assertNotContains(page, "Prepare Chapa checkout")
        self.client.post("/payments/orders/", {"checkout": "1", "request_id": str(uuid.uuid4())})
        self.assertEqual(Payment.objects.count(), 1)

    @patch.dict(os.environ, {"CHAPA_TEST_SECRET_KEY": "CHAPA_TEST_unit-only"})
    @patch("payments.adapters.ChapaV2TestAdapter.call")
    def test_v2_checkout_and_integer_cents_verification(self, call):
        from .adapters import ChapaV2TestAdapter, adapter_for
        payment = self.order()
        call.return_value = {"checkout_url": "https://checkout.chapa.global/pay/unit-test"}
        adapter = adapter_for("chapa")
        self.assertIsInstance(adapter, ChapaV2TestAdapter)
        adapter.start(payment, {"email": self.user["email"], "full_name": "Demo Member"})
        payload = call.call_args.args[1]
        self.assertEqual(payload["amount"], 50000)
        self.assertEqual(payload["merchant_reference"], payment.merchant_reference)
        self.assertLessEqual(len(payment.merchant_reference), 20)
        self.assertEqual(call.call_args.kwargs["idempotency_key"], str(payment.id))
        call.return_value = {"status": "SUCCESS", "merchant_reference": payment.merchant_reference, "amount": 50000, "currency": "ETB"}
        self.assertTrue(receipt_matches(payment, adapter.verify(payment)))
        for field, value in (("status", "PENDING"), ("amount", 500), ("merchant_reference", "other"), ("currency", "USD"), ("mode", "live")):
            original = call.return_value.copy()
            call.return_value[field] = value
            self.assertFalse(receipt_matches(payment, adapter.verify(payment)))
            call.return_value = original

    @patch.dict(os.environ, {"CHAPA_TEST_SECRET_KEY": "CHAPA_LIVE_unit-only"})
    def test_v2_rejects_live_credentials(self):
        from .adapters import ChapaV2TestAdapter
        with self.assertRaises(ProviderUnavailable):
            ChapaV2TestAdapter()


    @patch("payments.views.current_identity")
    def test_fee_summary_counts_only_verified_amounts_for_admin(self, identity):
        from django.utils import timezone

        order = self.order()
        url = "/payments/api/v1/reports/fees/"
        identity.return_value = self.user
        self.assertEqual(self.client.get(url).status_code, 403)
        identity.return_value = {**self.user, "role": "admin"}
        self.assertEqual(self.client.get(url).json(), {"fees": []})

        Payment.objects.filter(pk=order.pk).update(status="verified", verified_at=timezone.now())
        today = timezone.localdate().isoformat()
        rows = self.client.get(url, {"start": today, "end": today, "plan": "monthly"}).json()["fees"]
        self.assertEqual(rows, [{
            "plan": "monthly", "purpose": "initial", "provider": "mock",
            "currency": "ETB", "count": 1, "total": "500.00",
        }])
        self.assertEqual(self.client.get(url, {"plan": "yearly"}).json(), {"fees": []})
        self.assertEqual(self.client.get(url, {"start": "bad-date"}).status_code, 400)

    @patch("payments.views.current_identity", return_value={"role": "admin"})
    def test_fee_summary_preserves_two_decimal_places_for_grouped_payments(self, _identity):
        from django.utils import timezone

        for amount in (Decimal("500.03"), Decimal("500.07")):
            Payment.objects.create(
                account_id=uuid.uuid4(), application_id=uuid.uuid4(), request_id=uuid.uuid4(),
                plan="monthly", purpose="initial", provider="mock", amount=amount,
                status="verified", verified_at=timezone.now(),
            )
        row, = self.client.get("/payments/api/v1/reports/fees/").json()["fees"]
        self.assertEqual(row["count"], 2)
        self.assertEqual(row["total"], "1000.10")
