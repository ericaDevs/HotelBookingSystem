import json
from functools import wraps

from django.db.models import Avg, Count, Q
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from Admin.models import Contacts
from Billing.notification import send_guest_notification
from HotelSystem.views import get_contact_submissions
from Properties.models import Rooms
from Reservations.availability import (
    ACTIVE_STAY_STATUSES,
    transition_guest_booking_status,
)
from Reservations.models import Guests
from Staff.models import Users


def staff_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        staff_id = request.session.get("staff_user_id")
        staff_member = (
            Users.objects.filter(pk=staff_id).first()
            if isinstance(staff_id, int) and not isinstance(staff_id, bool)
            else None
        )
        if not staff_member:
            request.session.pop("staff_user_id", None)
            if request.method == "POST":
                return JsonResponse(
                    {"success": False, "message": "Staff sign-in is required."},
                    status=403,
                )
            return redirect("admin_portal:login")
        request.staff_member = staff_member
        return view_func(request, *args, **kwargs)

    return wrapped


def _dashboard_context(request, active_nav):
    staff_member = getattr(request, "staff_member", None)
    staff_name = (
        staff_member.fullname.strip()
        if staff_member and staff_member.fullname.strip()
        else "Front Desk Team"
    )
    initials = "".join(
        word[0].upper() for word in staff_name.split()[:2]
    ) or "FD"
    return {
        "active_nav": active_nav,
        "today": timezone.localdate(),
        "staff_name": staff_name,
        "staff_role": (
            staff_member.role.strip()
            if staff_member and staff_member.role.strip()
            else "Guest Services"
        ),
        "staff_initials": initials,
    }


def _reservation_rows(today):
    rows = []
    for guest in Guests.objects.select_related("room").order_by(
        "check_in_date", "full_name", "pk"
    ):
        if guest.booking_status == Guests.BookingStatus.CANCELLED:
            status, status_key = "Cancelled", "cancelled"
        elif guest.booking_status == Guests.BookingStatus.PENDING_PAYMENT:
            status, status_key = "Pending payment", "pending-payment"
        elif guest.booking_status == Guests.BookingStatus.CHECKED_OUT:
            status, status_key = "Checked out", "checked-out"
        elif guest.booking_status == Guests.BookingStatus.CHECKED_IN:
            status, status_key = "In house", "in-house"
        elif guest.check_out_date <= today:
            status, status_key = "Checked out", "checked-out"
        elif guest.check_in_date <= today:
            status, status_key = "In house", "in-house"
        else:
            status, status_key = "Upcoming", "upcoming"
        rows.append({
            "guest": guest,
            "status": status,
            "status_key": status_key,
        })
    return rows


def _room_rows(today):
    occupied_guests = Guests.objects.filter(
        check_in_date__lte=today,
        check_out_date__gt=today,
        room__isnull=False,
        booking_status__in=ACTIVE_STAY_STATUSES,
    ).select_related("room").order_by("check_in_date", "full_name", "pk")
    occupied_by_room = {}
    for guest in occupied_guests:
        occupied_by_room.setdefault(guest.room_id, guest)

    rows = []
    for room in Rooms.objects.order_by("room_number"):
        guest = occupied_by_room.get(room.pk)
        if room.status == Rooms.Status.UNAVAILABLE:
            status, status_key = "Unavailable", "unavailable"
        elif room.status == Rooms.Status.OCCUPIED or guest:
            status, status_key = "Occupied", "occupied"
        else:
            status, status_key = "Available", "available"
        rows.append({
            "room": room,
            "guest": guest,
            "status": status,
            "status_key": status_key,
        })
    return rows


def staff_login(request):
    return redirect("admin_portal:login")


def staff_logout(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    request.session.pop("staff_user_id", None)
    request.session.cycle_key()
    return redirect("admin_portal:login")


@staff_required
def staff_dashboard(request):
    today = timezone.localdate()
    room_rows = _room_rows(today)
    arrivals = list(
        Guests.objects.filter(
            check_in_date=today,
            booking_status__in=ACTIVE_STAY_STATUSES,
        )
        .select_related("room")
        .order_by("full_name", "pk")
    )
    departures = list(
        Guests.objects.filter(
            check_out_date=today,
            booking_status__in=ACTIVE_STAY_STATUSES,
        )
        .select_related("room")
        .order_by("full_name", "pk")
    )
    schedule_rows = [
        {"guest": guest, "movement": "Arrival", "movement_key": "arrival"}
        for guest in arrivals
    ] + [
        {"guest": guest, "movement": "Departure", "movement_key": "departure"}
        for guest in departures
    ]
    in_house = Guests.objects.filter(
        check_in_date__lte=today,
        check_out_date__gt=today,
        booking_status__in=ACTIVE_STAY_STATUSES,
    ).count()
    available_rooms = sum(row["status_key"] == "available" for row in room_rows)
    occupied_rooms = sum(row["status_key"] == "occupied" for row in room_rows)
    unavailable_rooms = sum(row["status_key"] == "unavailable" for row in room_rows)
    category_counts = {}
    for row in room_rows:
        category = row["room"].room_category
        category_counts[category] = category_counts.get(category, 0) + 1

    context = _dashboard_context(request, "dashboard")
    context.update({
        "arrivals_today": len(arrivals),
        "departures_today": len(departures),
        "in_house": in_house,
        "upcoming_reservations": Guests.objects.filter(
            check_in_date__gt=today,
            booking_status__in=ACTIVE_STAY_STATUSES,
        ).count(),
        "schedule_rows": schedule_rows,
        "available_rooms": available_rooms,
        "occupied_rooms": occupied_rooms,
        "unavailable_rooms": unavailable_rooms,
        "room_count": len(room_rows),
        "room_preview": room_rows[:8],
        "room_categories": [
            {"name": name, "count": count}
            for name, count in sorted(category_counts.items())
        ],
    })
    return render(request, "staff_portal/overview.html", context)


@staff_required
def staff_reservations(request):
    today = timezone.localdate()
    reservation_rows = _reservation_rows(today)
    in_house_count = sum(row["status_key"] == "in-house" for row in reservation_rows)
    upcoming_count = sum(row["status_key"] == "upcoming" for row in reservation_rows)
    checked_out_count = sum(row["status_key"] == "checked-out" for row in reservation_rows)
    context = _dashboard_context(request, "reservations")
    context.update({
        "reservations": reservation_rows,
        "total_reservations": len(reservation_rows),
        "arrivals_today": Guests.objects.filter(
            check_in_date=today,
            booking_status__in=ACTIVE_STAY_STATUSES,
        ).count(),
        "departures_today": Guests.objects.filter(
            check_out_date=today,
            booking_status__in=ACTIVE_STAY_STATUSES,
        ).count(),
        "in_house": in_house_count,
        "upcoming": upcoming_count,
        "checked_out": checked_out_count,
        "search_query": request.GET.get("q", "").strip(),
    })
    return render(request, "staff_portal/reservations.html", context)


@staff_required
@require_POST
def staff_update_guest_status(request, guest_id, action):
    guest = get_object_or_404(Guests.objects.select_related("room"), pk=guest_id)
    event_type = transition_guest_booking_status(guest, action)
    if event_type:
        send_guest_notification(guest, event_type)
    return redirect("staff:reservations")


@staff_required
def staff_rooms(request):
    today = timezone.localdate()
    room_rows = _room_rows(today)
    category_counts = {}
    for row in room_rows:
        category = row["room"].room_category
        category_counts[category] = category_counts.get(category, 0) + 1
    context = _dashboard_context(request, "rooms")
    context.update({
        "rooms": room_rows,
        "room_count": len(room_rows),
        "available_rooms": sum(row["status_key"] == "available" for row in room_rows),
        "occupied_rooms": sum(row["status_key"] == "occupied" for row in room_rows),
        "unavailable_rooms": sum(row["status_key"] == "unavailable" for row in room_rows),
        "room_categories": [
            {"name": name, "count": count}
            for name, count in sorted(category_counts.items())
        ],
        "average_rate": Rooms.objects.aggregate(value=Avg("price"))["value"] or 0,
    })
    return render(request, "staff_portal/rooms.html", context)


@staff_required
def staff_contacts(request):
    if request.method == "POST":
        if request.content_type != "application/json":
            return JsonResponse(
                {"success": False, "message": "Send the contact action as JSON."},
                status=415,
            )
        try:
            payload = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse(
                {"success": False, "message": "The request body is not valid JSON."},
                status=400,
            )
        if not isinstance(payload, dict) or payload.get("action") != "delete":
            return JsonResponse(
                {"success": False, "message": "Unsupported contact action."},
                status=400,
            )

        contact_id = payload.get("contact_id")
        if (
            not isinstance(contact_id, (str, int))
            or isinstance(contact_id, bool)
            or not str(contact_id).isdecimal()
            or len(str(contact_id)) > 19
            or int(contact_id) > 9223372036854775807
        ):
            return JsonResponse(
                {"success": False, "message": "Select a valid contact record."},
                status=400,
            )

        contact = Contacts.objects.filter(pk=int(contact_id)).first()
        if contact is None:
            return JsonResponse(
                {"success": False, "message": "This contact record no longer exists."},
                status=404,
            )

        contact.delete()
        return JsonResponse(
            {"success": True, "message": "Contact record deleted."},
        )

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET", "POST"])

    contact_messages = get_contact_submissions()
    metrics = contact_messages.aggregate(
        total=Count("pk"),
        rooms=Count("pk", filter=Q(inquery_type="rooms")),
        events=Count("pk", filter=Q(inquery_type="conferences")),
        other=Count(
            "pk",
            filter=~Q(inquery_type__in=("rooms", "conferences")),
        ),
    )
    context = _dashboard_context(request, "contacts")
    context.update({
        "contact_messages": contact_messages,
        "contact_metrics": metrics,
    })
    return render(request, "staff_portal/contacts.html", context)