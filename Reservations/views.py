import json
import re
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponseNotAllowed, JsonResponse
from django.db import transaction
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from Billing.services import (
    PaymentConfigurationError,
    create_payment_token,
    ensure_payhero_configured,
    normalize_mpesa_phone,
    payment_amount_for_guest,
    start_payment_for_guest,
)
from Properties.models import Rooms
from Reservations.availability import (
    available_rooms_for_dates,
    has_room_conflict,
)
from Reservations.models import Guests

from Billing.notification import send_guest_notification


def bookings(request):
    if request.method == "POST":
        if request.content_type != "application/json":
            return JsonResponse(
                {"ok": False, "errors": {"form": ["Send booking details as JSON."]}},
                status=415,
            )

        try:
            payload = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse(
                {"ok": False, "errors": {"form": ["The booking data is not valid JSON."]}},
                status=400,
            )

        if not isinstance(payload, dict):
            return JsonResponse(
                {"ok": False, "errors": {"form": ["The booking data must be a JSON object."]}},
                status=400,
            )

        text_fields = (
            "full_name",
            "Id_no",
            "email",
            "phone_number",
            "county_of_origin",
            "country",
        )
        values = {}
        errors = {}
        for field in text_fields:
            value = payload.get(field)
            if not isinstance(value, str):
                errors[field] = ["This field is required."]
                continue
            value = " ".join(value.strip().split())
            if field == "email":
                value = value.lower()
            elif field == "phone_number":
                value = re.sub(r"[\s()-]", "", value)
            values[field] = value
            if not value:
                errors[field] = ["This field is required."]
            elif field == "phone_number" and not re.fullmatch(r"\+?\d{7,15}", value):
                errors[field] = ["Enter a valid phone number using 7 to 15 digits."]

        check_in = parse_date(payload.get("check_in_date", "")) if isinstance(
            payload.get("check_in_date"), str
        ) else None
        check_out = parse_date(payload.get("check_out_date", "")) if isinstance(
            payload.get("check_out_date"), str
        ) else None
        if check_in is None:
            errors["check_in_date"] = ["Enter a valid check-in date."]
        elif check_in < timezone.localdate():
            errors["check_in_date"] = ["Check-in cannot be in the past."]
        if check_out is None:
            errors["check_out_date"] = ["Enter a valid check-out date."]
        if check_in and check_out and check_out <= check_in:
            errors["check_out_date"] = ["Check-out must be after check-in."]

        room_id = payload.get("room")
        room = None
        if (
            not isinstance(room_id, (str, int))
            or isinstance(room_id, bool)
            or not str(room_id).isdecimal()
            or len(str(room_id)) > 19
            or int(room_id) > 9223372036854775807
        ):
            errors["room"] = ["Select an available room."]
        else:
            room = Rooms.objects.filter(
                pk=int(room_id),
                status=Rooms.Status.AVAILABLE,
            ).first()
            if room is None:
                errors["room"] = ["The selected room is not available."]
            elif check_in and check_out and check_out > check_in and has_room_conflict(
                room, check_in, check_out
            ):
                errors["room"] = [
                    "The selected room is already reserved for part of those dates."
                ]

        payment_method = payload.get("payment_method")
        if payment_method not in ("M-Pesa", "Pay on Arrival"):
            errors["payment_method"] = ["Select a valid payment method."]

        mpesa_phone = None
        if payment_method == "M-Pesa":
            raw_mpesa_phone = payload.get("mpesa_phone_number") or values.get("phone_number", "")
            if not isinstance(raw_mpesa_phone, str):
                errors["mpesa_phone_number"] = ["Enter a valid M-Pesa phone number."]
            else:
                try:
                    mpesa_phone = normalize_mpesa_phone(raw_mpesa_phone)
                except ValueError as exc:
                    errors["mpesa_phone_number"] = [str(exc)]

        if errors:
            return JsonResponse({"ok": False, "errors": errors}, status=400)

        if payment_method == "M-Pesa":
            try:
                ensure_payhero_configured()
                payment_amount_for_guest(
                    Guests(
                        check_in_date=check_in,
                        check_out_date=check_out,
                        room=room,
                    )
                )
            except PaymentConfigurationError as exc:
                return JsonResponse({"ok": False, "errors": {"payment_method": [str(exc)]}}, status=503)
            except ValueError as exc:
                return JsonResponse({"ok": False, "errors": {"payment_method": [str(exc)]}}, status=400)

        guest = Guests(
            **values,
            check_in_date=check_in,
            check_out_date=check_out,
            room=room,
            booking_status=(
                Guests.BookingStatus.PENDING_PAYMENT
                if payment_method == "M-Pesa"
                else Guests.BookingStatus.CONFIRMED
            ),
        )
        try:
            guest.full_clean()
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                errors = {
                    field: [str(message) for message in messages]
                    for field, messages in exc.message_dict.items()
                }
            else:
                errors = {"form": [str(message) for message in exc.messages]}
            return JsonResponse({"ok": False, "errors": errors}, status=400)

        with transaction.atomic():
            locked_room = (
                Rooms.objects.select_for_update()
                .filter(pk=room.pk, status=Rooms.Status.AVAILABLE)
                .first()
            )
            if locked_room is None:
                return JsonResponse(
                    {"ok": False, "errors": {"room": ["The selected room is not available."]}},
                    status=400,
                )
            if has_room_conflict(locked_room, check_in, check_out):
                return JsonResponse(
                    {
                        "ok": False,
                        "errors": {
                            "room": ["The selected room is already reserved for part of those dates."]
                        },
                    },
                    status=409,
                )
            guest.room = locked_room
            guest.save()

        if payment_method == "M-Pesa":
            guest_pk = guest.pk
            tx, payment_status = start_payment_for_guest(guest, mpesa_phone)
            if payment_status != "FAILED" and guest.pk is not None:
                pending_ids = list(request.session.get("pending_booking_ids", []))
                if guest.pk not in pending_ids:
                    pending_ids.append(guest.pk)
                    request.session["pending_booking_ids"] = pending_ids[-10:]
            return JsonResponse(
                {
                    "ok": payment_status != "FAILED",
                    "message": (
                        "Payment failed. The booking was not confirmed."
                        if payment_status == "FAILED"
                        else "Payment is not confirmed yet."
                    ),
                    "guest_id": guest_pk if payment_status == "FAILED" else guest.pk,
                    "payment_status": payment_status,
                    "payment_token": (
                        create_payment_token(guest.pk)
                        if payment_status != "FAILED" and guest.pk is not None
                        else None
                    ),
                    "reference": str(tx.external_reference),
                    "amount": tx.amount,
                    "status_url": reverse(
                        "payment_status",
                        args=[tx.external_reference],
                    ),
                },
                status=502 if payment_status == "FAILED" else 202,
            )

        send_guest_notification(
            guest, "BOOKING CONFIRMED", attach_pdf=True 
        )

        return JsonResponse(
            {
                "ok": True,
                "message": "Booking confirmed.",
                "guest_id": guest.pk,
                "payment_method": payment_method,
            },
            status=201,
        )

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])

    today = timezone.localdate()
    check_in_date = parse_date(request.GET.get("check_in_date", ""))
    if check_in_date is None or check_in_date < today:
        check_in_date = today
    check_out_date = parse_date(request.GET.get("check_out_date", ""))
    if check_out_date is None or check_out_date <= check_in_date:
        check_out_date = check_in_date + timedelta(days=3)

    rooms = available_rooms_for_dates(check_in_date, check_out_date)
    selected_room = None
    room_id = request.GET.get("room")
    if room_id:
        if not room_id.isdecimal():
            raise Http404
        selected_room = get_object_or_404(
            Rooms.objects.filter(status=Rooms.Status.AVAILABLE),
            pk=int(room_id),
        )
        if not rooms.filter(pk=selected_room.pk).exists():
            selected_room = None

    return render(
        request,
        "bookings.html",
        {
            "rooms": rooms,
            "selected_room": selected_room,
            "today": today,
            "check_in_date": check_in_date,
            "check_out_date": check_out_date,
            "check_out_min": check_in_date + timedelta(days=1),
        },
    )
