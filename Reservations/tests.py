import json
from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone

from Properties.models import Rooms
from .models import Guests


class BookingSubmissionTests(TestCase):
    def setUp(self):
        self.room = Rooms.objects.create(
            room_number=101,
            room_category="Standard",
            price="120.00",
            status=Rooms.Status.AVAILABLE,
        )
        self.payload = {
            "full_name": "  Ada   Guest ",
            "Id_no": "ID-123",
            "email": "ADA@example.com",
            "phone_number": "+254 712 345 678",
            "county_of_origin": " Kitui ",
            "country": " Kenya ",
            "check_in_date": (timezone.localdate() + timedelta(days=1)).isoformat(),
            "check_out_date": (timezone.localdate() + timedelta(days=3)).isoformat(),
            "room": str(self.room.pk),
            "payment_method": "M-Pesa",
        }

    def post_booking(self, payload):
        return self.client.post(
            "/bookings/",
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_booking_page_renders_with_external_validation_script(self):
        response = self.client.get("/bookings/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "js/bookings.js")

    def test_booking_page_prefills_selected_room_and_future_dates(self):
        check_in = timezone.localdate() + timedelta(days=5)
        check_out = check_in + timedelta(days=2)

        response = self.client.get(
            "/bookings/",
            {
                "room": self.room.pk,
                "check_in_date": check_in.isoformat(),
                "check_out_date": check_out.isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["selected_room"], self.room)
        self.assertEqual(response.context["check_in_date"], check_in)
        self.assertEqual(response.context["check_out_date"], check_out)
        self.assertContains(response, f'value="{check_in.isoformat()}"')
        self.assertContains(response, f'value="{check_out.isoformat()}"')

    def test_booking_page_lists_only_available_rooms(self):
        occupied = Rooms.objects.create(
            room_number=102,
            room_category="Standard",
            price="120.00",
            status=Rooms.Status.OCCUPIED,
        )
        unavailable = Rooms.objects.create(
            room_number=103,
            room_category="Standard",
            price="120.00",
            status=Rooms.Status.UNAVAILABLE,
        )

        response = self.client.get("/bookings/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["rooms"]), [self.room])
        self.assertNotContains(response, f'value="{occupied.pk}"')
        self.assertNotContains(response, f'value="{unavailable.pk}"')

    def test_valid_json_saves_clean_guest_record(self):
        response = self.post_booking(self.payload)

        self.assertEqual(response.status_code, 201)
        guest = Guests.objects.get(pk=response.json()["guest_id"])
        self.assertEqual(guest.full_name, "Ada Guest")
        self.assertEqual(guest.email, "ada@example.com")
        self.assertEqual(guest.phone_number, "+254712345678")
        self.assertEqual(guest.room, self.room)
        self.room.refresh_from_db()
        self.assertEqual(self.room.status, Rooms.Status.OCCUPIED)

    def test_invalid_stay_dates_are_rejected(self):
        self.payload["check_out_date"] = self.payload["check_in_date"]

        response = self.post_booking(self.payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("check_out_date", response.json()["errors"])
        self.assertEqual(Guests.objects.count(), 0)

    def test_duplicate_email_is_rejected_by_model_validation(self):
        Guests.objects.create(
            full_name="Existing Guest",
            Id_no="ID-999",
            email="ada@example.com",
            phone_number="0712345678",
            county_of_origin="Kitui",
            country="Kenya",
            check_in_date=date.today() + timedelta(days=5),
            check_out_date=date.today() + timedelta(days=7),
            room=self.room,
        )

        response = self.post_booking(self.payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json()["errors"])
        self.assertEqual(Guests.objects.count(), 1)

    def test_unavailable_room_is_rejected(self):
        self.room.status = Rooms.Status.UNAVAILABLE
        self.room.save(update_fields=["status"])

        response = self.post_booking(self.payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("room", response.json()["errors"])
        self.assertEqual(Guests.objects.count(), 0)

    def test_occupied_room_is_rejected(self):
        self.room.status = Rooms.Status.OCCUPIED
        self.room.save(update_fields=["status"])

        response = self.post_booking(self.payload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("room", response.json()["errors"])
        self.assertEqual(Guests.objects.count(), 0)

    def test_room_can_be_booked_by_different_guests_for_non_overlapping_dates(self):
        start = timezone.localdate() + timedelta(days=4)
        Guests.objects.create(
            full_name="First Guest",
            Id_no="ID-001",
            email="first@example.com",
            phone_number="0712345678",
            county_of_origin="Kitui",
            country="Kenya",
            check_in_date=start,
            check_out_date=start + timedelta(days=2),
            room=self.room,
        )
        self.payload.update({
            "email": "second@example.com",
            "check_in_date": (start + timedelta(days=2)).isoformat(),
            "check_out_date": (start + timedelta(days=4)).isoformat(),
        })

        response = self.post_booking(self.payload)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Guests.objects.filter(room=self.room).count(), 2)

    def test_overlapping_stay_and_past_check_in_are_rejected(self):
        start = timezone.localdate() + timedelta(days=4)
        Guests.objects.create(
            full_name="Existing Guest",
            Id_no="ID-001",
            email="existing@example.com",
            phone_number="0712345678",
            county_of_origin="Kitui",
            country="Kenya",
            check_in_date=start,
            check_out_date=start + timedelta(days=3),
            room=self.room,
        )
        self.payload.update({
            "check_in_date": (start + timedelta(days=1)).isoformat(),
            "check_out_date": (start + timedelta(days=4)).isoformat(),
        })

        overlap_response = self.post_booking(self.payload)
        self.assertEqual(overlap_response.status_code, 400)
        self.assertIn("room", overlap_response.json()["errors"])

        self.payload.update({
            "email": "past@example.com",
            "check_in_date": (timezone.localdate() - timedelta(days=1)).isoformat(),
            "check_out_date": timezone.localdate().isoformat(),
        })
        past_response = self.post_booking(self.payload)
        self.assertEqual(past_response.status_code, 400)
        self.assertIn("check_in_date", past_response.json()["errors"])
