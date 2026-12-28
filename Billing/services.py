import json
import logging
import re
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.core import signing
from django.db import transaction as db_transaction

from .models import PaymentTransaction


PAYMENT_TOKEN_SALT = "billing.initiate_stk"
PAYMENT_TOKEN_MAX_AGE = 60 * 60  # 1 hour


def create_payment_token(guest_id):
    return signing.dumps({"guest_id": int(guest_id)}, salt=PAYMENT_TOKEN_SALT)


def verify_payment_token(token, guest_id):
    if not isinstance(token, str) or not token:
        return False
    try:
        data = signing.loads(
            token,
            salt=PAYMENT_TOKEN_SALT,
            max_age=PAYMENT_TOKEN_MAX_AGE,
        )
    except signing.BadSignature:
        return False
    return isinstance(data, dict) and data.get("guest_id") == int(guest_id)


logger = logging.getLogger(__name__)

_SENSITIVE_PROVIDER_FIELDS = (
    "authorization",
    "callback",
    "credential",
    "email",
    "msisdn",
    "password",
    "phone",
    "secret",
    "token",
)


class PaymentConfigurationError(Exception):
    pass


def _safe_provider_details(value):
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if any(field in str(key).lower() for field in _SENSITIVE_PROVIDER_FIELDS)
            else _safe_provider_details(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_safe_provider_details(item) for item in value]
    if isinstance(value, str):
        value = re.sub(
            r"\b(?:\+?254|0)?[17]\d{8}\b",
            "[REDACTED_PHONE]",
            value,
        )
        value = re.sub(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
            "[REDACTED_EMAIL]",
            value,
        )
        return value[:500]
    return value


# VALIDATE PHONE NUMBER
def normalize_mpesa_phone(phone):
    if not isinstance(phone, str):
        raise ValueError("Enter a valid Kenyan M-Pesa number.")
    phone = re.sub(r"[\s()-]", "", phone)
    if phone.startswith("+"):
        phone = phone[1:]
    if phone.startswith("0") and len(phone) == 10:
        phone = "254" + phone[1:]
    elif phone.startswith(("7", "1")) and len(phone) == 9:
        phone = "254" + phone
    if not re.fullmatch(r"254[17]\d{8}", phone):
        raise ValueError("Enter a valid Kenyan M-Pesa number.")
    return phone


# VALIDATE PAYMENT FOR GUEST, No of nights to pay for and total amount to pay
def payment_amount_for_guest(guest):
    nights = (guest.check_out_date - guest.check_in_date).days
    amount = (guest.room.price * nights).quantize(
        Decimal("1"),
        rounding=ROUND_HALF_UP,
    )
    if amount < 1:
        raise ValueError("The stay total must be at least KES 1.")
    return int(amount)


# PAYHERO VALIDATION
def ensure_payhero_configured():
    callback_url = getattr(settings, "PAYHERO_CALLBACK_URL", None)
    callback_token = getattr(settings, "PAYHERO_CALLBACK_TOKEN", None)
    parsed_callback_url = urlsplit(callback_url or "")
    token_is_valid = bool(
        callback_token
        and re.fullmatch(r"[A-Za-z0-9_-]{32,128}", callback_token)
    )
    expected_path = f"/payments/callback/{callback_token}/" if token_is_valid else ""
    if (
        not getattr(settings, "PAYHERO_API_USERNAME", None)
        or not getattr(settings, "PAYHERO_API_PASSWORD", None)
        or not getattr(settings, "PAYHERO_CHANNEL_ID", 0)
        or parsed_callback_url.scheme != "https"
        or parsed_callback_url.path != expected_path
    ):
        raise PaymentConfigurationError(
            "PayHero credentials, channel ID, a 32-character callback token, and its matching public HTTPS callback URL are required."
        )


# INITIATE PAYMENT WITH PAYHERO
def start_payment_for_guest(guest, phone):
    ensure_payhero_configured()
    phone = normalize_mpesa_phone(phone)

    if guest.booking_status != guest.BookingStatus.PENDING_PAYMENT:
        raise ValueError("This booking is not awaiting M-Pesa payment.")

    existing = PaymentTransaction.objects.filter(
        guest=guest,
        status="PENDING",
    ).order_by("-created_at").first()
    if existing:
        return existing, "PENDING"

    amount = payment_amount_for_guest(guest)
    tx = PaymentTransaction.objects.create(
        guest=guest,
        category="room",
        phone_number=phone,
        amount=amount,
    )
    payload = {
        "amount": amount,
        "phone_number": phone,
        "channel_id": settings.PAYHERO_CHANNEL_ID,
        "provider": "m-pesa",
        "external_reference": str(tx.external_reference),
        "callback_url": settings.PAYHERO_CALLBACK_URL,
    }

    try:
        response = requests.post(
            "https://backend.payhero.co.ke/api/v2/payments",
            json=payload,
            auth=(settings.PAYHERO_API_USERNAME, settings.PAYHERO_API_PASSWORD),
            timeout=15,
        )
    except requests.RequestException:
        logger.exception("PayHero payment request outcome is unknown.")
        return tx, "PENDING"

    try:
        result = response.json()
    except ValueError:
        logger.warning("PayHero returned a non-JSON payment response.")
        return tx, "PENDING"

    if not isinstance(result, dict):
        logger.warning("PayHero returned an unexpected payment response.")
        return tx, "PENDING"

    accepted = response.status_code in (200, 201) and (
        result.get("success") is True
        or str(result.get("status", "")).upper() == "QUEUED"
    )
    if accepted:
        tx.checkout_request_id = result.get("CheckoutRequestID", "") or ""
        tx.save(update_fields=["checkout_request_id"])
        return tx, "QUEUED"

    if response.status_code >= 400 or result.get("success") is False:
        logger.error(
            "PayHero rejected payment initiation: reference=%s amount=%s "
            "channel_id=%s http_status=%s response=%s",
            tx.external_reference,
            amount,
            settings.PAYHERO_CHANNEL_ID,
            response.status_code,
            json.dumps(_safe_provider_details(result), ensure_ascii=True)[:1500],
        )
        with db_transaction.atomic():
            tx.delete()
            guest.delete()
        return tx, "FAILED"

    logger.warning("PayHero payment request returned an unrecognized response.")
    return tx, "PENDING"
