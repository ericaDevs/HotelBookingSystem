from django.db import transaction

from Properties.models import Rooms
from Reservations.models import Guests

NON_BLOCKING_STATUSES = [
    Guests.BookingStatus.CANCELLED,
    Guests.BookingStatus.CHECKED_OUT,
]

ACTIVE_STAY_STATUSES = [
    Guests.BookingStatus.CONFIRMED,
    Guests.BookingStatus.CHECKED_IN,
]


def has_room_conflict(room, check_in_date, check_out_date, exclude_guest_id=None):
    reservations = Guests.objects.filter(
        room=room,
        check_in_date__lt=check_out_date,
        check_out_date__gt=check_in_date,
    ).exclude(
        booking_status__in=NON_BLOCKING_STATUSES
    )
    if exclude_guest_id is not None:
        reservations = reservations.exclude(pk=exclude_guest_id)
    return reservations.exists()


def available_rooms_for_dates(check_in_date, check_out_date):
    conflicting_room_ids = (
        Guests.objects.filter(
            room__isnull=False,
            check_in_date__lt=check_out_date,
            check_out_date__gt=check_in_date,
        )
        .exclude(booking_status__in=NON_BLOCKING_STATUSES)
        .values_list("room_id", flat=True)
    )
    return (
        Rooms.objects.filter(status=Rooms.Status.AVAILABLE)
        .exclude(pk__in=conflicting_room_ids)
        .order_by("room_number")
    )


def add_current_availability(rooms, today):
    rooms = list(rooms)
    occupied_room_ids = set(
        Guests.objects.filter(
            room_id__in=[room.pk for room in rooms],
            check_in_date__lte=today,
            check_out_date__gt=today,
            booking_status__in=ACTIVE_STAY_STATUSES,
        ).values_list("room_id", flat=True)
    )

    for room in rooms:
        if room.status == Rooms.Status.UNAVAILABLE:
            room.current_status = "Unavailable"
            room.current_status_key = "unavailable"
        elif (
            room.status == Rooms.Status.OCCUPIED
            or room.pk in occupied_room_ids
        ):
            room.current_status = "Occupied"
            room.current_status_key = "occupied"
        else:
            room.current_status = "Available"
            room.current_status_key = "available"
    return rooms


def transition_guest_booking_status(guest, action):
    """Apply a validated check-in, check-out, or cancel transition.

    Returns the notification event string if a guest email should be sent,
    or None if no state transition occurred.
    """
    event_type = None
    with transaction.atomic():
        locked_guest = (
            Guests.objects.select_for_update(of=("self",))
            .select_related("room")
            .get(pk=guest.pk)
        )
        if (
            action == "check_in"
            and locked_guest.booking_status == Guests.BookingStatus.CONFIRMED
        ):
            locked_guest.booking_status = Guests.BookingStatus.CHECKED_IN
            locked_guest.save(update_fields=["booking_status"])
            if locked_guest.room and locked_guest.room.status == Rooms.Status.AVAILABLE:
                locked_guest.room.status = Rooms.Status.OCCUPIED
                locked_guest.room.save(update_fields=["status"])
            event_type = "CHECKING IN"

        elif (
            action == "check_out"
            and locked_guest.booking_status == Guests.BookingStatus.CHECKED_IN
        ):
            locked_guest.booking_status = Guests.BookingStatus.CHECKED_OUT
            locked_guest.save(update_fields=["booking_status"])
            if locked_guest.room and locked_guest.room.status == Rooms.Status.OCCUPIED:
                locked_guest.room.status = Rooms.Status.AVAILABLE
                locked_guest.room.save(update_fields=["status"])
            event_type = "CHECKING OUT"

        elif (
            action == "cancel"
            and locked_guest.booking_status
            in (
                Guests.BookingStatus.PENDING_PAYMENT,
                Guests.BookingStatus.CONFIRMED,
            )
        ):
            locked_guest.booking_status = Guests.BookingStatus.CANCELLED
            locked_guest.save(update_fields=["booking_status"])

    guest.refresh_from_db()
    return event_type
