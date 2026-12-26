from typing_extensions import NoExtraItems
import json
import hmac
import re

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from Reservations.models import Guests
from Billing.models import PaymentTransaction
from Billing.notification import send_guest_notification
from Billing.services import (
    PaymentConfigurationError,
    start_payment_for_guest,
)

PAYMENT_STATUS_CACHE_TIMEOUT = 60 * 60 * 24


def _payment_status_cache_key(external_reference):
    return f"payment-status:{external_reference}"


def _json_body(request):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _payment_response(tx, status, status_code=202):
    message = {
        "QUEUED": "Payment prompt sent. Enter your M-Pesa PIN to continue.",
        "PENDING": "Payment status is pending confirmation. Do not retry yet.",
        "FAILED": "Payment could not be initiated. The booking was not confirmed.",
    }[status]
    return JsonResponse(
        {
            "status": status,
            "message": message,
            "reference": str(tx.external_reference),
            "amount": tx.amount,
            "status_url": reverse(
                "payment_status",
                args=[tx.external_reference],
            ),
        },
        status=status_code,
    )



# INITIATE STK PUSH
@require_POST
def initiate_stk_push(request):
    payload = _json_body(request)
    if payload is None:
        return JsonResponse({"error": "Send payment details as a JSON object."}, status=400)

    guest_id = payload.get("guest_id")
    if (
        isinstance(guest_id, bool)
        or not isinstance(guest_id, (int, str))
        or not str(guest_id).isdecimal()
        or len(str(guest_id)) > 19
    ):
        return JsonResponse({"error": "A valid booking ID is required."}, status=400)

    guest = Guests.objects.select_related("room").filter(pk=int(guest_id)).first()
    if guest is None:
        return JsonResponse({"error": "Booking not found."}, status=404)

    try:
        tx, status = start_payment_for_guest(
            guest,
            payload.get("phone_number", ""),
        )
    except PaymentConfigurationError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    if status == "FAILED":
        return _payment_response(tx, status, status_code=502)
    return _payment_response(tx, status)



# PAYHERO CALLBACK
@csrf_exempt
@require_POST
def payhero_callback(request, callback_token):
    expected_token = getattr(settings, "PAYHERO_CALLBACK_TOKEN", "") or ""
    if (
        not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", expected_token)
        or not hmac.compare_digest(callback_token, expected_token)
    ):
        return JsonResponse({"error": "Callback authorization failed."}, status=404)

    payload = _json_body(request)
    if payload is None:
        return JsonResponse({"error": "Expected a JSON object."}, status=400)

    response_data = payload.get("response", payload)
    if not isinstance(response_data, dict):
        return JsonResponse({"error": "Invalid callback response data."}, status=400)

    external_reference = response_data.get(
        "ExternalReference",
        response_data.get("external_reference"),
    )
    if not isinstance(external_reference, str) or not external_reference or len(external_reference) > 50:
        return JsonResponse({"error": "External reference is required."}, status=400)

    result_code = response_data.get(
        "ResultCode",
        response_data.get("result_code"),
    )
    result_status = str(
        response_data.get("Status", response_data.get("status", ""))
    ).strip().lower()
    receipt = response_data.get(
        "MpesaReceiptNumber",
        response_data.get("mpesa_receipt_number", ""),
    ) or ""
    failed = (
        result_code is not None and str(result_code) != "0"
    ) or result_status in {"failed", "cancelled", "canceled"}
    succeeded = not failed and (
        str(result_code) == "0" or result_status == "success"
    )
    
    
    # Validate the callback amount against the expected payment amount
    callback_amount = response_data.get("Amount", response_data.get("amount"))
    if callback_amount is not None:
        try:
            if int(callback_amount) != int(
                PaymentTransaction.objects.get(
                    external_reference=external_reference,
                ).amount
            ):
                return JsonResponse({"error": "Payment amount does not match."}, status=400)
        except (PaymentTransaction.DoesNotExist, TypeError, ValueError):
            return JsonResponse({"error": "Invalid callback amount or reference."}, status=400)
    if not succeeded and not failed:
        return JsonResponse({"status": "pending"}, status=202)

    failed_status = None

    confirmed_guest = None
    confirmed_tx = None

    with transaction.atomic():
        tx = (
            PaymentTransaction.objects.select_for_update(of=("self",))
            .select_related("guest", "guest__room")
            .filter(external_reference=external_reference)
            .first()
        )
        if tx is None:
            return JsonResponse({"error": "Payment reference not found."}, status=404)
        if tx.status != "PENDING":
            return JsonResponse({"status": "already processed"})

        if succeeded:
            tx.status = "SUCCESS"
            tx.mpesa_receipt = str(receipt)[:50]
            tx.save(update_fields=["status", "mpesa_receipt"])
            guest = tx.guest
            if guest and guest.booking_status == Guests.BookingStatus.PENDING_PAYMENT:
                guest.booking_status = Guests.BookingStatus.CONFIRMED
                guest.save(update_fields=["booking_status"])
                confirmed_guest = guest
                confirmed_tx = tx
        else:
            failed_status = {
                "reference": str(tx.external_reference),
                "status": "FAILED",
                "booking_status": Guests.BookingStatus.CANCELLED,
            }
            guest = tx.guest
            if guest and guest.booking_status == Guests.BookingStatus.PENDING_PAYMENT:
                guest.delete()
            tx.delete()

    if failed_status:
        cache.set(
            _payment_status_cache_key(external_reference),
            failed_status,
            timeout=PAYMENT_STATUS_CACHE_TIMEOUT,
        )

    if succeeded:
        send_guest_notification(
            tx.guest,
            "PAYMENT RECEIVED",
            transaction=tx,
            attach_pdf=True,
        )

    return JsonResponse({"status": "received"})



@require_GET
def payment_status(request, external_reference):
    tx = PaymentTransaction.objects.filter(
        external_reference=external_reference,
    ).only(
        "external_reference",
        "status",
        "guest__booking_status",
    ).first()
    if tx is None:
        cached_status = cache.get(_payment_status_cache_key(external_reference))
        if cached_status is None:
            return JsonResponse({"error": "Payment reference not found."}, status=404)
        return JsonResponse(cached_status)

    return JsonResponse(
        {
            "reference": str(tx.external_reference),
            "status": tx.status,
            "booking_status": tx.guest.booking_status if tx.guest else None,
        }
    )
