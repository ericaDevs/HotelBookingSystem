import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.test import TestCase, override_settings
from django.utils import timezone

from Properties.models import Rooms
from Reservations.models import Guests
from .models import PaymentTransaction


@override_settings(
    PAYHERO_API_USERNAME="test-user",
    PAYHERO_API_PASSWORD="test-password",
    PAYHERO_CHANNEL_ID=123,
    PAYHERO_CALLBACK_URL=f"https://hotel.example/payments/callback/{'a' * 32}/",
    PAYHERO_CALLBACK_TOKEN="a" * 32,
)
class PayHeroCallbackTests(TestCase):
    callback_token = "a" * 32

    def setUp(self):
        self.room = Rooms.objects.create(
            room_number="P-101",
            room_category="Standard",
            price=Decimal("120.25"),
        )
        check_in = timezone.localdate() + timedelta(days=2)
        self.guest = Guests.objects.create(
            full_name="Payment Guest",
            Id_no="ID-123",
            email="payment@example.com",
            phone_number="0712345678",
            county_of_origin="Kitui",
            country="Kenya",
            check_in_date=check_in,
            check_out_date=check_in + timedelta(days=2),
            room=self.room,
            booking_status=Guests.BookingStatus.PENDING_PAYMENT,
        )
        self.tx = PaymentTransaction.objects.create(
            guest=self.guest,
            category="room",
            phone_number="254712345678",
            amount=241,
        )

    def post_callback(self, data):
        return self.client.post(
            f"/payments/callback/{self.callback_token}/",
            data=json.dumps(data),
            content_type="application/json",
        )

    def test_success_callback_confirms_booking_and_status_endpoint_reports_it(self):
        response = self.post_callback(
            {
                "response": {
                    "ExternalReference": str(self.tx.external_reference),
                    "ResultCode": 0,
                    "MpesaReceiptNumber": "QAB123",
                }
            }
        )

        self.assertEqual(response.status_code, 200)
        self.tx.refresh_from_db()
        self.guest.refresh_from_db()
        self.assertEqual(self.tx.status, "SUCCESS")
        self.assertEqual(self.tx.mpesa_receipt, "QAB123")
        self.assertEqual(self.guest.booking_status, Guests.BookingStatus.CONFIRMED)

        status_response = self.client.get(
            f"/payments/status/{self.tx.external_reference}/"
        )
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.json()["status"], "SUCCESS")
        self.assertEqual(status_response.json()["booking_status"], "CONFIRMED")

    def test_callback_with_wrong_token_is_rejected(self):
        response = self.client.post(
            "/payments/callback/wrong-token/",
            data=json.dumps(
                {
                    "ExternalReference": str(self.tx.external_reference),
                    "ResultCode": 0,
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 404)
        self.tx.refresh_from_db()
        self.guest.refresh_from_db()
        self.assertEqual(self.tx.status, "PENDING")
        self.assertEqual(self.guest.booking_status, Guests.BookingStatus.PENDING_PAYMENT)

    def test_failure_callback_deletes_pending_payment_and_booking(self):
        external_reference = self.tx.external_reference
        response = self.post_callback(
            {
                "ExternalReference": str(external_reference),
                "ResultCode": 1,
                "Status": "Failed",
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            PaymentTransaction.objects.filter(external_reference=external_reference).exists()
        )
        self.assertFalse(Guests.objects.filter(pk=self.guest.pk).exists())
        status_response = self.client.get(f"/payments/status/{external_reference}/")
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.json()["status"], "FAILED")
        self.assertEqual(
            status_response.json()["booking_status"],
            Guests.BookingStatus.CANCELLED,
        )

    def test_unknown_callback_result_does_not_confirm_booking(self):
        response = self.post_callback(
            {
                "ExternalReference": str(self.tx.external_reference),
                "Status": "Processing",
            }
        )

        self.assertEqual(response.status_code, 202)
        self.tx.refresh_from_db()
        self.guest.refresh_from_db()
        self.assertEqual(self.tx.status, "PENDING")
        self.assertEqual(self.guest.booking_status, Guests.BookingStatus.PENDING_PAYMENT)

    def test_conflicting_success_and_failure_signals_delete_pending_records(self):
        external_reference = self.tx.external_reference
        response = self.post_callback(
            {
                "ExternalReference": str(external_reference),
                "ResultCode": 1,
                "Status": "Success",
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            PaymentTransaction.objects.filter(external_reference=external_reference).exists()
        )
        self.assertFalse(Guests.objects.filter(pk=self.guest.pk).exists())

    @override_settings(
        PAYHERO_API_USERNAME="test-user",
        PAYHERO_API_PASSWORD="test-password",
        PAYHERO_CHANNEL_ID=123,
        PAYHERO_CALLBACK_URL=f"https://hotel.example/payments/callback/{'a' * 32}/",
        PAYHERO_CALLBACK_TOKEN="a" * 32,
    )
    @patch("Billing.services.requests.post")
    def test_pay_endpoint_uses_server_calculated_stay_total(self, mock_post):
        self.tx.delete()
        response_data = Mock()
        response_data.status_code = 201
        response_data.json.return_value = {"status": "QUEUED"}
        mock_post.return_value = response_data

        response = self.client.post(
            "/payments/pay/",
            data=json.dumps(
                {
                    "guest_id": self.guest.pk,
                    "phone_number": "0712345678",
                    "amount": 1,
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "QUEUED")
        self.assertEqual(response.json()["amount"], 241)
        self.assertEqual(mock_post.call_args.kwargs["json"]["amount"], 241)
        self.guest.refresh_from_db()
        self.assertEqual(self.guest.booking_status, Guests.BookingStatus.PENDING_PAYMENT)

    @patch("Billing.services.requests.post")
    def test_payhero_rejection_is_logged_without_exposing_customer_phone(self, mock_post):
        self.tx.delete()
        response_data = Mock()
        response_data.status_code = 400
        response_data.json.return_value = {
            "success": False,
            "message": "Channel is not enabled for phone 254712345678",
        }
        mock_post.return_value = response_data

        with self.assertLogs("Billing.services", level="ERROR") as captured:
            response = self.client.post(
                "/payments/pay/",
                data=json.dumps(
                    {
                        "guest_id": self.guest.pk,
                        "phone_number": "0712345678",
                    }
                ),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()["status"], "FAILED")
        self.assertNotIn("254712345678", "\n".join(captured.output))
        self.assertIn("Channel is not enabled", "\n".join(captured.output))
        self.assertFalse(Guests.objects.filter(pk=self.guest.pk).exists())
        self.assertFalse(
            PaymentTransaction.objects.filter(guest_id=self.guest.pk).exists()
        )
