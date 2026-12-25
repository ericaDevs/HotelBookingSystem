import base64
import logging
import uuid
from decimal import Decimal

import requests
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

from Billing.models import Receipt

logger = logging.getLogger(__name__)

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"

EVENT_SUBJECTS = {
    "BOOKING CONFIRMED": "Booking Confirmed - Intercounty Gardens Hotel",
    "PAYMENT RECEIVED": "Payment Receipt - Intercounty Gardens Hotel",
    "CHECKING IN": "Welcome! Check-in Confirmed - Intercounty Gardens Hotel",
    "CHECKING OUT": "Thank You for Staying With Us - Intercounty Gardens Hotel",
}


def _generate_receipt_number():
    """Generate a unique receipt number within 16 chars (e.g. ICGH-2026-A1B2C3)."""
    year = timezone.localdate().year
    token = uuid.uuid4().hex[:6].upper()
    return f"ICGH-{year}-{token}"


def _calculate_amount(guest, transaction=None):
    """Use transaction amount if available, otherwise calculate room stay total."""
    if transaction is not None:
        return Decimal(str(transaction.amount))
    try:
        nights = max(1, (guest.check_out_date - guest.check_in_date).days)
        return (guest.room.price * nights).quantize(Decimal("0.01"))
    except (AttributeError, TypeError):
        return Decimal("0.00")


def _build_email_html(guest, receipt, event_type, transaction=None):
    """Build a clean HTML email body for each guest notification event."""
    room_number = guest.room.room_number if getattr(guest, "room", None) else "N/A"
    check_in = getattr(guest, "check_in_date", "N/A")
    check_out = getattr(guest, "check_out_date", "N/A")

    intro_map = {
        "BOOKING CONFIRMED": "Your reservation has been confirmed. We look forward to hosting you.",
        "PAYMENT RECEIVED": "Thank you! We have received your M-Pesa payment and confirmed your booking.",
        "CHECKING IN": "Welcome to Intercounty Gardens Hotel! Your check-in is complete.",
        "CHECKING OUT": "Thank you for staying with us. Your check-out is complete and we hope to welcome you again.",
    }
    intro = intro_map.get(event_type, "Here is an update regarding your reservation.")

    mpesa_line = ""
    if transaction is not None and transaction.mpesa_receipt:
        mpesa_line = f"<p><strong>M-Pesa Receipt:</strong> {transaction.mpesa_receipt}</p>"

    return f"""
    <div style="font-family: Arial, sans-serif; color: #1f2937; max-width: 600px; margin: 0 auto;">
      <h2 style="color: #4c1d95; margin-bottom: 8px;">Intercounty Gardens Hotel</h2>
      <p>Dear {guest.full_name},</p>
      <p>{intro}</p>
      <div style="background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 16px; margin: 20px 0;">
        <p><strong>Receipt Number:</strong> {receipt.receipt_number}</p>
        <p><strong>Room:</strong> {room_number}</p>
        <p><strong>Check-in:</strong> {check_in}</p>
        <p><strong>Check-out:</strong> {check_out}</p>
        <p><strong>Amount:</strong> KES {receipt.amount:,.2f}</p>
        {mpesa_line}
      </div>
      <p style="font-size: 13px; color: #6b7280;">
        If you have any questions, please reply to this email or contact our front desk.
      </p>
    </div>
    """.strip()


def _generate_pdf_bytes(guest, receipt, transaction=None):
    """Render receipt HTML template to PDF bytes via WeasyPrint.

    Returns None if WeasyPrint or the template is not yet configured.
    """
    try:
        from weasyprint import HTML

        html = render_to_string(
            "receipt_pdf.html",
            {
                "guest": guest,
                "receipt": receipt,
                "transaction": transaction,
                "room": getattr(guest, "room", None),
            },
        )
        return HTML(string=html).write_pdf()
    except Exception:
        logger.exception(
            "Could not generate PDF receipt for %s.",
            receipt.receipt_number,
        )
        return None


def send_guest_notification(guest, event_type, transaction=None, attach_pdf=False):
    """Create a Receipt record and send a transactional email to the guest via Brevo.

    Never raises on email/PDF failures so bookings and payment callbacks are not blocked.
    Returns the Receipt instance (or None if the guest has no email).
    """
    if not guest or not getattr(guest, "email", None):
        logger.warning("Skipping %s notification: guest has no email.", event_type)
        return None

    amount = _calculate_amount(guest, transaction=transaction)
    receipt = Receipt.objects.create(
        receipt_number=_generate_receipt_number(),
        guest=guest,
        transaction=transaction,
        sent_to=guest.email,
        amount=amount,
        event_type=event_type,
        status="PENDING",
    )

    api_key = getattr(settings, "BREVO_API_KEY", "") or ""
    sender_email = getattr(settings, "BREVO_SENDER_EMAIL", "") or ""
    sender_name = getattr(settings, "BREVO_SENDER_NAME", "Intercounty Gardens Hotel")

    if not api_key or not sender_email:
        logger.error(
            "Brevo is not configured (BREVO_API_KEY / BREVO_SENDER_EMAIL missing). "
            "Receipt %s marked FAILED.",
            receipt.receipt_number,
        )
        receipt.status = "FAILED"
        receipt.save(update_fields=["status"])
        return receipt

    payload = {
        "sender": {"name": sender_name, "email": sender_email},
        "to": [{"email": guest.email, "name": guest.full_name}],
        "subject": EVENT_SUBJECTS.get(
            event_type, "Notification - Intercounty Gardens Hotel"
        ),
        "htmlContent": _build_email_html(
            guest, receipt, event_type, transaction=transaction
        ),
    }

    if attach_pdf:
        pdf_bytes = _generate_pdf_bytes(guest, receipt, transaction=transaction)
        if pdf_bytes:
            payload["attachment"] = [
                {
                    "name": f"{receipt.receipt_number}.pdf",
                    "content": base64.b64encode(pdf_bytes).decode("utf-8"),
                }
            ]

    try:
        response = requests.post(
            BREVO_API_URL,
            json=payload,
            headers={
                "api-key": api_key,
                "content-type": "application/json",
                "accept": "application/json",
            },
            timeout=15,
        )
        if not response.ok:
            logger.error(
                "Brevo rejected email for receipt %s (%s): HTTP %s - %s",
                receipt.receipt_number,
                event_type,
                response.status_code,
                response.text,
            )
            receipt.status = "FAILED"
            receipt.save(update_fields=["status"])
            return receipt
    except requests.RequestException:
        logger.exception(
            "Failed to send Brevo email for receipt %s (%s).",
            receipt.receipt_number,
            event_type,
        )
        receipt.status = "FAILED"
        receipt.save(update_fields=["status"])
        return receipt

    receipt.status = "SENT"
    receipt.sent_at = timezone.now()
    receipt.save(update_fields=["status", "sent_at"])
    return receipt
