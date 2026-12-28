import json
from datetime import timedelta
from decimal import Decimal

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from Admin.models import Contacts
from Properties.models import Rooms
from Reservations.models import Guests
from Staff.models import Users


class PortalLoginPageTests(TestCase):
    def test_staff_login_redirects_to_shared_login(self):
        response = self.client.get(reverse("staff:login"))

        self.assertRedirects(response, reverse("admin_portal:login"))

    def test_staff_logout_clears_staff_session(self):
        session = self.client.session
        session["staff_user_id"] = 7
        session["admin_user_id"] = 8
        session.save()

        response = self.client.post(reverse("staff:logout"))

        self.assertRedirects(response, reverse("admin_portal:login"))
        self.assertNotIn("staff_user_id", self.client.session)
        self.assertEqual(self.client.session["admin_user_id"], 8)


class StaffPortalPageTests(TestCase):
    def setUp(self):
        self.staff_member = Users.objects.create(
            fullname="Test Staff",
            username="test-staff",
            email="test-staff@example.com",
            phone="0712345678",
            role="Front desk",
            password="not-used",
        )
        session = self.client.session
        session["staff_user_id"] = self.staff_member.pk
        session.save()

        today = timezone.localdate()
        self.room = Rooms.objects.create(
            room_number=123,
            room_category="Kings",
            price=Decimal("2000.00"),
        )
        self.unavailable_room = Rooms.objects.create(
            room_number=124,
            room_category="Garden",
            price=Decimal("3000.00"),
            status=Rooms.Status.UNAVAILABLE,
        )
        Rooms.objects.create(
            room_number=125,
            room_category="Suite",
            price=Decimal("5000.00"),
        )
        self.arrival = self.create_guest(
            "Arrival Guest", "arrival@example.com", today, today + timedelta(days=1), self.room
        )
        self.departure = self.create_guest(
            "Departure Guest",
            "departure@example.com",
            today - timedelta(days=1),
            today,
            self.unavailable_room,
        )
        self.upcoming = self.create_guest(
            "Future Guest",
            "future@example.com",
            today + timedelta(days=2),
            today + timedelta(days=3),
        )
        self.past = self.create_guest(
            "Past Guest",
            "past@example.com",
            today - timedelta(days=3),
            today - timedelta(days=2),
        )

    def create_guest(self, name, email, check_in, check_out, room=None):
        return Guests.objects.create(
            full_name=name,
            Id_no=f"ID-{name.split()[0]}",
            email=email,
            phone_number="0712345678",
            county_of_origin="Kitui",
            country="Kenya",
            check_in_date=check_in,
            check_out_date=check_out,
            room=room,
        )

    def test_overview_uses_live_reservation_and_room_data(self):
        response = self.client.get(reverse("staff:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Today's guest movement")
        self.assertContains(response, "Arrival Guest")
        self.assertContains(response, "Departure Guest")
        self.assertEqual(response.context["arrivals_today"], 1)
        self.assertEqual(response.context["departures_today"], 1)
        self.assertEqual(response.context["in_house"], 1)
        self.assertEqual(response.context["available_rooms"], 1)
        self.assertEqual(response.context["occupied_rooms"], 1)
        self.assertEqual(response.context["unavailable_rooms"], 1)

    def test_staff_modules_render_database_backed_records(self):
        Contacts.objects.create(
            full_name="Website Customer",
            email="website.customer@example.com",
            phone_number="+254712345678",
            inquery_type="rooms",
            subject="Room inquiry",
            message="Please share availability.",
        )
        pages = (
            ("staff:reservations", "Guest Reservations", "Arrival Guest"),
            ("staff:contacts", "Customer Contacts", "website.customer@example.com"),
            ("staff:rooms", "Room Availability", "Room 123"),
        )
        for route, heading, record in pages:
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, heading)
                self.assertContains(response, record)
                self.assertContains(
                    response,
                    f'action="{reverse("staff:logout")}"',
                )

    def test_staff_contacts_module_displays_saved_contact_form_submissions(self):
        Contacts.objects.create(
            full_name="Website Customer",
            email="website.customer@example.com",
            phone_number="+254712345678",
            inquery_type="conferences",
            subject="Wedding enquiry",
            message="Please send the wedding package details.",
        )

        response = self.client.get(reverse("staff:contacts"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Customer Contacts")
        self.assertContains(response, "Website Customer")
        self.assertContains(response, "website.customer@example.com")
        self.assertContains(response, "Wedding enquiry")
        self.assertContains(response, "Please send the wedding package details.")
        self.assertNotContains(response, "arrival@example.com")
        self.assertEqual(response.context["contact_metrics"]["total"], 1)
        self.assertContains(response, 'data-contact-action="view"')
        self.assertContains(response, 'data-contact-action="reply"')
        self.assertContains(response, 'data-contact-action="delete"')

    def test_staff_can_delete_a_contact_submission(self):
        contact = Contacts.objects.create(
            full_name="Delete Customer",
            email="delete.customer@example.com",
            phone_number="+254712345678",
            inquery_type="feedback",
            subject="Feedback",
            message="Please remove this submission.",
        )

        response = self.client.post(
            reverse("staff:contacts"),
            data=json.dumps({"action": "delete", "contact_id": contact.pk}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["success"])
        self.assertFalse(Contacts.objects.filter(pk=contact.pk).exists())

    def test_staff_portal_requires_staff_session(self):
        anonymous_client = Client()

        for route_name in (
            "staff:dashboard",
            "staff:reservations",
            "staff:rooms",
            "staff:contacts",
        ):
            with self.subTest(route=route_name):
                page_response = anonymous_client.get(reverse(route_name))
                self.assertRedirects(page_response, reverse("admin_portal:login"))

        delete_response = anonymous_client.post(
            reverse("staff:contacts"),
            data=json.dumps({"action": "delete", "contact_id": 1}),
            content_type="application/json",
        )
        self.assertEqual(delete_response.status_code, 403)

    def test_staff_can_check_in_and_check_out_guest(self):
        self.client.post(
            reverse("staff:update_guest_status", args=[self.arrival.pk, "check_in"])
        )
        self.arrival.refresh_from_db()
        self.room.refresh_from_db()
        self.assertEqual(self.arrival.booking_status, Guests.BookingStatus.CHECKED_IN)
        self.assertEqual(self.room.status, Rooms.Status.OCCUPIED)

        self.client.post(
            reverse("staff:update_guest_status", args=[self.arrival.pk, "check_out"])
        )
        self.arrival.refresh_from_db()
        self.room.refresh_from_db()
        self.assertEqual(self.arrival.booking_status, Guests.BookingStatus.CHECKED_OUT)
        self.assertEqual(self.room.status, Rooms.Status.AVAILABLE)

    def test_global_reservation_search_is_preserved_in_reservation_module(self):
        response = self.client.get(
            reverse("staff:reservations"),
            {"q": "Arrival Guest"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="Arrival Guest"')
        self.assertContains(response, "data-status=\"in-house\"", html=False)
