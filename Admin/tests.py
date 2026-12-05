import json
from io import BytesIO
from tempfile import TemporaryDirectory
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import check_password, make_password
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from Billing.models import Payments
from Admin.models import Contacts
from Properties.models import Rooms
from Reservations.models import Guests
from Staff.models import Users


class AdminPortalPageTests(TestCase):
    def setUp(self):
        admin = Users.objects.create(
            fullname='Dashboard Test Admin',
            username='dashboard-test-admin',
            email='dashboard-admin@example.com',
            phone='0712345678',
            role='Admin',
            password=make_password('dashboard-pass-123'),
        )
        session = self.client.session
        session['admin_user_id'] = admin.pk
        session.save()

    def test_home_booking_bar_defaults_to_future_dates(self):
        today = timezone.localdate()
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            f'id="checkin" type="date" value="{today.isoformat()}" min="{today.isoformat()}"',
        )
        self.assertContains(
            response,
            f'id="checkout" type="date" value="{(today + timedelta(days=3)).isoformat()}"',
        )

    def test_admin_login_page_renders(self):
        response = self.client.get(reverse('admin_portal:login'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Welcome back')
        self.assertContains(response, 'Team portal')
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="role"')
        self.assertContains(response, 'name="password"')

    def test_admin_dashboard_has_admin_navigation_only(self):
        response = self.client.get(reverse('admin_portal:overview'))

        self.assertEqual(response.status_code, 200)
        for label in ('Overview', 'Rooms', 'Staff', 'Revenue', 'Reservations', 'Sign out'):
            with self.subTest(label=label):
                self.assertContains(response, label)
        self.assertNotContains(response, 'Staff Shift')
        self.assertNotContains(response, reverse('staff:dashboard'))
        self.assertContains(
            response,
            f'action="{reverse("admin_portal:logout")}"',
        )

    def test_admin_dashboard_redirects_without_admin_session(self):
        session = self.client.session
        session.pop('admin_user_id', None)
        session.save()

        pages = (
            'overview',
            'dashboard',
            'reservations',
            'rooms',
            'staff',
            'revenue',
            'contacts',
        )
        for page in pages:
            with self.subTest(page=page):
                response = self.client.get(reverse(f'admin_portal:{page}'))
                self.assertRedirects(response, reverse('admin_portal:login'))

    def test_admin_sign_out_preserves_staff_session(self):
        session = self.client.session
        session['admin_user_id'] = 7
        session['staff_user_id'] = 8
        session.save()

        response = self.client.post(reverse('admin_portal:logout'))

        self.assertRedirects(response, reverse('admin_portal:login'))
        self.assertNotIn('admin_user_id', self.client.session)
        self.assertEqual(self.client.session['staff_user_id'], 8)

    def test_admin_login_authenticates_and_redirects_by_role(self):
        admin = Users.objects.create(
            fullname='Portal Admin',
            username='portal-admin',
            email='admin@example.com',
            phone='0712345678',
            role='Admin',
            password=make_password('admin-pass-123'),
        )
        session = self.client.session
        session['staff_user_id'] = 456
        session.save()
        response = self.client.post(reverse('admin_portal:login'), {
            'username': 'portal-admin',
            'role': 'Admin',
            'password': 'admin-pass-123',
        })

        self.assertRedirects(response, reverse('admin_portal:overview'))
        self.assertEqual(self.client.session['admin_user_id'], admin.pk)
        self.assertEqual(self.client.session['staff_user_id'], 456)

    def test_login_api_authenticates_staff_and_returns_named_route(self):
        staff_member = Users.objects.create(
            fullname='API Staff',
            username='api-staff',
            email='api-staff@example.com',
            phone='0712345678',
            role='Front desk',
            password=make_password('api-pass-123'),
        )
        session = self.client.session
        session['admin_user_id'] = 789
        session.save()
        response = self.client.post(
            reverse('admin_portal:login_api'),
            data=json.dumps({
                'username': 'api-staff',
                'role': 'Staff',
                'password': 'api-pass-123',
            }),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {'success': True, 'redirect_url': reverse('staff:dashboard')},
        )
        self.assertEqual(self.client.session['staff_user_id'], staff_member.pk)
        self.assertEqual(self.client.session['admin_user_id'], 789)

    def test_login_api_returns_json_errors_for_invalid_requests(self):
        api_url = reverse('admin_portal:login_api')
        missing_fields = self.client.post(
            api_url,
            data=json.dumps({'username': 'someone', 'role': 'Staff'}),
            content_type='application/json',
        )
        self.assertEqual(missing_fields.status_code, 400)
        self.assertIn('message', missing_fields.json())

        invalid_credentials = self.client.post(
            api_url,
            data=json.dumps({
                'username': 'missing-user',
                'role': 'Staff',
                'password': 'wrong-password',
            }),
            content_type='application/json',
        )
        self.assertEqual(invalid_credentials.status_code, 401)
        self.assertEqual(
            invalid_credentials.json()['message'],
            'Invalid username, role, or password.',
        )

        malformed_json = self.client.post(
            api_url,
            data='{',
            content_type='application/json',
        )
        self.assertEqual(malformed_json.status_code, 400)

        unsupported_method = self.client.get(api_url)
        self.assertEqual(unsupported_method.status_code, 405)

    def test_staff_login_authenticates_and_rejects_admin_role_mismatch(self):
        existing_admin_id = self.client.session['admin_user_id']
        staff_member = Users.objects.create(
            fullname='Portal Staff',
            username='portal-staff',
            email='staff@example.com',
            phone='0712345678',
            role='Front desk',
            password=make_password('staff-pass-123'),
        )
        response = self.client.post(reverse('admin_portal:login'), {
            'username': 'portal-staff',
            'role': 'Staff',
            'password': 'staff-pass-123',
        })

        self.assertRedirects(response, reverse('staff:dashboard'))
        self.assertEqual(self.client.session['staff_user_id'], staff_member.pk)

        response = self.client.post(reverse('admin_portal:login'), {
            'username': 'portal-staff',
            'role': 'Admin',
            'password': 'staff-pass-123',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session['admin_user_id'], existing_admin_id)
        self.assertEqual(self.client.session['staff_user_id'], staff_member.pk)

    def test_staff_login_redirects_to_shared_login(self):
        response = self.client.get(reverse('staff:login'))

        self.assertRedirects(response, reverse('admin_portal:login'))

    def test_admin_dashboard_renders(self):
        response = self.client.get(reverse('admin_portal:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Recent reservations')
        self.assertContains(response, 'Hotel performance summary')

    def test_admin_overview_uses_live_reservation_and_room_metrics(self):
        room = Rooms.objects.create(
            room_number=41,
            room_category='Garden suite',
            price=Decimal('12000.00'),
        )
        today = timezone.localdate()
        Guests.objects.create(
            full_name='Current Guest',
            Id_no='ID41',
            email='current.guest@example.com',
            phone_number='0712345678',
            county_of_origin='Kitui',
            country='Kenya',
            check_in_date=today,
            check_out_date=today + timedelta(days=2),
            room=room,
        )

        response = self.client.get(reverse('admin_portal:overview'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['in_house_guests'], 1)
        self.assertEqual(response.context['today_arrivals'], 1)
        self.assertEqual(response.context['occupied_rooms'], 1)
        self.assertEqual(response.context['occupancy_percent'], 100)
        self.assertContains(response, 'Current Guest')
        self.assertContains(response, 'In house')

    def test_management_pages_render(self):
        for page in ('reservations', 'rooms', 'staff', 'revenue'):
            with self.subTest(page=page):
                response = self.client.get(reverse(f'admin_portal:{page}'))
                self.assertEqual(response.status_code, 200)

    def test_room_form_offers_all_statuses(self):
        response = self.client.get(reverse('admin_portal:rooms'))

        self.assertContains(response, 'name="status"')
        for room_status in Rooms.Status.values:
            with self.subTest(status=room_status):
                self.assertContains(response, f'value="{room_status}"')

    def test_room_crud(self):
        url = reverse('admin_portal:rooms')
        response = self.client.post(url, {
            'action': 'create_room',
            'room_number': '12',
            'room_category': 'Garden suite',
            'price': '12500.00',
            'status': Rooms.Status.AVAILABLE,
        })
        self.assertRedirects(response, url)
        room = Rooms.objects.get(room_number=12)
        self.assertEqual(room.price, Decimal('12500.00'))

        self.client.post(url, {
            'action': 'update_room',
            'room_id': room.pk,
            'room_number': '12',
            'room_category': 'Deluxe suite',
            'price': '15000.00',
            'status': Rooms.Status.OCCUPIED,
        })
        room.refresh_from_db()
        self.assertEqual(room.room_category, 'Deluxe suite')
        self.assertEqual(room.status, Rooms.Status.OCCUPIED)

        self.client.post(url, {'action': 'delete_room', 'room_id': room.pk})
        self.assertFalse(Rooms.objects.filter(pk=room.pk).exists())

    def test_room_crud_accepts_text_room_number_and_two_shilling_rate(self):
        response = self.client.post(reverse('admin_portal:rooms'), {
            'action': 'create_room',
            'room_number': 'A101',
            'room_category': 'Garden suite',
            'price': '2',
            'status': Rooms.Status.AVAILABLE,
        })

        self.assertRedirects(response, reverse('admin_portal:rooms'))
        room = Rooms.objects.get(room_number='A101')
        self.assertEqual(room.price, Decimal('2.00'))

    def test_room_management_accepts_six_room_images(self):
        room = Rooms.objects.create(
            room_number=14,
            room_category='Garden suite',
            price=Decimal('12500.00'),
        )
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1)).save(image_buffer, format='PNG')
        image_content = image_buffer.getvalue()
        uploads = [
            SimpleUploadedFile(
                f'room-{index}.png',
                image_content,
                content_type='image/png',
            )
            for index in range(6)
        ]

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(reverse('admin_portal:rooms'), {
                'action': 'update_room',
                'room_id': room.pk,
                'room_number': room.room_number,
                'room_category': room.room_category,
                'price': str(room.price),
                'status': Rooms.Status.AVAILABLE,
                'room_images': uploads,
            })

        self.assertRedirects(response, reverse('admin_portal:rooms'))
        self.assertEqual(room.images.count(), 6)

    def test_room_management_rejects_non_image_uploads(self):
        room = Rooms.objects.create(
            room_number=15,
            room_category='Garden suite',
            price=Decimal('12500.00'),
        )

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(reverse('admin_portal:rooms'), {
                'action': 'update_room',
                'room_id': room.pk,
                'room_number': room.room_number,
                'room_category': room.room_category,
                'price': str(room.price),
                'status': Rooms.Status.AVAILABLE,
                'room_images': SimpleUploadedFile(
                    'not-an-image.png',
                    b'not an image',
                    content_type='image/png',
                ),
            })

        self.assertRedirects(response, reverse('admin_portal:rooms'))
        self.assertEqual(room.images.count(), 0)

    def test_room_bulk_status_updates_only_selected_rooms(self):
        selected = [
            Rooms.objects.create(
                room_number=61 + index,
                room_category='Garden suite',
                price=Decimal('12000.00'),
            )
            for index in range(2)
        ]
        other = Rooms.objects.create(
            room_number=63,
            room_category='Garden suite',
            price=Decimal('12000.00'),
        )
        url = reverse('admin_portal:rooms')

        response = self.client.post(url, {
            'action': 'bulk_status',
            'room_ids': [room.pk for room in selected],
            'bulk_status': Rooms.Status.UNAVAILABLE,
        })

        self.assertRedirects(response, url)
        for room in selected:
            room.refresh_from_db()
            self.assertEqual(room.status, Rooms.Status.UNAVAILABLE)
        other.refresh_from_db()
        self.assertEqual(other.status, Rooms.Status.AVAILABLE)

    def test_reservation_create_links_room_and_rejects_overlaps(self):
        room = Rooms.objects.create(
            room_number=3,
            room_category='Garden room',
            price=Decimal('8000.00'),
        )
        url = reverse('admin_portal:reservations')
        start = timezone.localdate() + timedelta(days=5)
        payload = {
            'action': 'create_reservation',
            'full_name': 'Test Guest',
            'email': 'guest@example.com',
            'phone_number': '0712345678',
            'id_no': 'A123456',
            'county_of_origin': 'Kitui',
            'country': 'Kenya',
            'check_in_date': start.isoformat(),
            'check_out_date': (start + timedelta(days=3)).isoformat(),
            'room': room.pk,
        }
        response = self.client.post(url, payload)
        self.assertRedirects(response, url)
        reservation = Guests.objects.get(email='guest@example.com')
        self.assertEqual(reservation.room, room)
        room.refresh_from_db()
        self.assertEqual(room.status, Rooms.Status.OCCUPIED)

        payload.update({
            'email': 'other@example.com',
            'check_in_date': (start + timedelta(days=1)).isoformat(),
            'check_out_date': (start + timedelta(days=4)).isoformat(),
        })
        self.client.post(url, payload)
        self.assertFalse(Guests.objects.filter(email='other@example.com').exists())

        payload.update({
            'email': 'next.guest@example.com',
            'check_in_date': (start + timedelta(days=3)).isoformat(),
            'check_out_date': (start + timedelta(days=5)).isoformat(),
        })
        self.client.post(url, payload)
        self.assertFalse(Guests.objects.filter(email='next.guest@example.com').exists())
        room.status = Rooms.Status.AVAILABLE
        room.save(update_fields=['status'])
        self.client.post(url, payload)
        self.assertTrue(Guests.objects.filter(email='next.guest@example.com').exists())

    def test_reservation_update_and_delete(self):
        room = Rooms.objects.create(
            room_number=4,
            room_category='Garden room',
            price=Decimal('8000.00'),
        )
        start = timezone.localdate() + timedelta(days=5)
        reservation = Guests.objects.create(
            full_name='Original Guest',
            Id_no='ID100',
            email='original.guest@example.com',
            phone_number='0712345678',
            county_of_origin='Kitui',
            country='Kenya',
            check_in_date=start,
            check_out_date=start + timedelta(days=2),
        )
        payment = Payments.objects.create(
            guest=reservation,
            phone_number='0712345678',
            amount=Decimal('8000.00'),
            payment_method='Cash',
            category='room',
        )
        url = reverse('admin_portal:reservations')

        response = self.client.post(url, {
            'action': 'update_reservation',
            'reservation_id': reservation.pk,
            'full_name': 'Updated Guest',
            'email': 'updated.guest@example.com',
            'phone_number': '0712345679',
            'id_no': 'ID101',
            'county_of_origin': 'Nairobi',
            'country': 'Kenya',
            'check_in_date': (start + timedelta(days=1)).isoformat(),
            'check_out_date': (start + timedelta(days=4)).isoformat(),
            'room': room.pk,
        })

        self.assertRedirects(response, url)
        reservation.refresh_from_db()
        self.assertEqual(reservation.full_name, 'Updated Guest')
        self.assertEqual(reservation.room, room)
        self.assertEqual(reservation.check_in_date, start + timedelta(days=1))
        self.assertTrue(Payments.objects.filter(pk=payment.pk).exists())

        response = self.client.post(url, {
            'action': 'delete_reservation',
            'reservation_id': reservation.pk,
        })

        self.assertRedirects(response, url)
        self.assertFalse(Guests.objects.filter(pk=reservation.pk).exists())
        self.assertFalse(Payments.objects.filter(pk=payment.pk).exists())

    def test_admin_cannot_create_reservation_with_past_check_in(self):
        room = Rooms.objects.create(
            room_number=5,
            room_category='Garden room',
            price=Decimal('8000.00'),
        )
        response = self.client.post(reverse('admin_portal:reservations'), {
            'action': 'create_reservation',
            'full_name': 'Past Stay Guest',
            'email': 'past.stay@example.com',
            'phone_number': '0712345678',
            'id_no': 'A123456',
            'county_of_origin': 'Kitui',
            'country': 'Kenya',
            'check_in_date': (timezone.localdate() - timedelta(days=1)).isoformat(),
            'check_out_date': timezone.localdate().isoformat(),
            'room': room.pk,
        })

        self.assertRedirects(response, reverse('admin_portal:reservations'))
        self.assertFalse(Guests.objects.filter(email='past.stay@example.com').exists())

    def test_reservations_page_renders_filterable_guest_rows(self):
        room = Rooms.objects.create(
            room_number=55,
            room_category='Garden suite',
            price=Decimal('12000.00'),
        )
        today = timezone.localdate()
        Guests.objects.create(
            full_name='Reservation Test Guest',
            Id_no='ID55',
            email='reservation.test@example.com',
            phone_number='0712345678',
            county_of_origin='Kitui',
            country='Kenya',
            check_in_date=today,
            check_out_date=today + timedelta(days=2),
            room=room,
        )

        response = self.client.get(reverse('admin_portal:reservations'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Reservation Test Guest')
        self.assertContains(response, 'data-status="in-house"')
        self.assertContains(response, 'Filter reservations by stay status')
        self.assertContains(response, 'Download Roster')
        self.assertContains(response, 'data-delete-reservation')
        self.assertContains(response, 'payment records linked to this reservation')

    def test_staff_crud_hashes_password(self):
        url = reverse('admin_portal:staff')
        response = self.client.post(url, {
            'action': 'create_staff',
            'fullname': 'Taylor Staff',
            'username': 'taylor',
            'email': 'taylor@example.com',
            'phone': '0712345678',
            'role': 'Front desk',
            'password': 'test-pass-123',
        })
        self.assertRedirects(response, url)
        member = Users.objects.get(username='taylor')
        self.assertTrue(check_password('test-pass-123', member.password))
        self.assertNotEqual(member.password, 'test-pass-123')

        self.client.post(url, {
            'action': 'delete_staff',
            'staff_id': member.pk,
        })
        self.assertFalse(Users.objects.filter(pk=member.pk).exists())

    def test_revenue_separates_room_and_food_payments(self):
        room = Rooms.objects.create(
            room_number=22,
            room_category='Suite',
            price=Decimal('10000.00'),
        )
        guest = Guests.objects.create(
            full_name='Payment Guest',
            Id_no='ID22',
            email='payment@example.com',
            phone_number='0711111111',
            county_of_origin='Kitui',
            country='Kenya',
            check_in_date=date(2026, 12, 1),
            check_out_date=date(2026, 12, 2),
            room=room,
        )
        Payments.objects.create(
            guest=guest,
            phone_number='0711111111',
            amount=Decimal('10000.00'),
            payment_method='M-Pesa',
            category='room',
        )
        Payments.objects.create(
            guest=guest,
            phone_number='0711111111',
            amount=Decimal('1500.00'),
            payment_method='Cash',
            category='food',
        )

        response = self.client.get(reverse('admin_portal:revenue'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['room_revenue'], Decimal('10000.00'))
        self.assertEqual(response.context['food_revenue'], Decimal('1500.00'))

        rooms_response = self.client.get(reverse('admin_portal:rooms'))
        room_row = rooms_response.context['rooms'].get(pk=room.pk)
        self.assertEqual(room_row.room_revenue, Decimal('10000.00'))


class AdminContactsModuleTests(TestCase):
    def setUp(self):
        self.admin = Users.objects.create(
            fullname='Portal Admin',
            username='portal-admin',
            email='admin@example.com',
            phone='0712345678',
            role='Admin',
            password=make_password('admin-pass-123'),
        )
        session = self.client.session
        session['admin_user_id'] = self.admin.pk
        session.save()

    def test_admin_login_session_can_navigate_to_contacts(self):
        session = self.client.session
        session.pop('admin_user_id', None)
        session.save()

        login_response = self.client.post(
            reverse('admin_portal:login_api'),
            data=json.dumps({
                'username': 'portal-admin',
                'role': 'Admin',
                'password': 'admin-pass-123',
            }),
            content_type='application/json',
        )
        self.assertEqual(login_response.status_code, 200)

        response = self.client.get(reverse('admin_portal:contacts'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Customer Contacts')

    def test_admin_contacts_module_uses_admin_dashboard_and_lists_submissions(self):
        contact = Contacts.objects.create(
            full_name='Alex Guest',
            email='alex@example.com',
            phone_number='0712345678',
            inquery_type='rooms',
            subject='Room reservation',
            message='Please send room availability.',
        )

        response = self.client.get(reverse('admin_portal:contacts'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'ADMIN CONSOLE')
        self.assertContains(response, 'Customer Contacts')
        self.assertContains(response, 'Alex Guest')
        self.assertContains(
            response,
            f'action="{reverse("admin_portal:contacts")}"',
        )
        self.assertEqual(response.context['contact_metrics']['total'], 1)

    def test_admin_can_delete_contact_submission(self):
        contact = Contacts.objects.create(
            full_name='Alex Guest',
            email='alex@example.com',
            phone_number='0712345678',
            inquery_type='rooms',
            subject='Room reservation',
            message='Please send room availability.',
        )

        response = self.client.post(
            reverse('admin_portal:contacts'),
            data=json.dumps({'action': 'delete', 'contact_id': contact.pk}),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        self.assertFalse(Contacts.objects.filter(pk=contact.pk).exists())

    def test_staff_session_cannot_access_admin_contacts(self):
        session = self.client.session
        session.pop('admin_user_id', None)
        session['staff_user_id'] = self.admin.pk
        session.save()

        response = self.client.get(reverse('admin_portal:contacts'))

        self.assertRedirects(response, reverse('admin_portal:login'))


class ContactSubmissionTests(TestCase):
    def setUp(self):
        self.payload = {
            'full_name': '  Alex   Guest ',
            'email': 'ALEX@example.com',
            'phone_number': '+254 712 345 678',
            'inquery_type': 'rooms',
            'subject': '  Room   reservation ',
            'message': ' I would like to ask about availability. ',
        }

    def post_contact(self, payload):
        return self.client.post(
            reverse('contact'),
            data=json.dumps(payload),
            content_type='application/json',
        )

    def test_contact_page_renders_validation_script(self):
        response = self.client.get(reverse('contact'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'js/contacts.js')
        self.assertContains(response, 'id="faq"')

    def test_about_and_gallery_calls_to_action_use_working_routes(self):
        pages = (
            (reverse('about'), reverse('bookings'), reverse('contact')),
            (reverse('gallery'), reverse('bookings'), reverse('contact')),
        )
        for path, booking_url, contact_url in pages:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f'href="{booking_url}"')
                self.assertContains(response, f'href="{contact_url}"')
                self.assertNotContains(response, 'href="#"')

    def test_valid_contact_json_is_cleaned_and_saved(self):
        response = self.post_contact(self.payload)

        self.assertEqual(response.status_code, 201)
        contact = Contacts.objects.get(pk=response.json()['contact_id'])
        self.assertEqual(contact.full_name, 'Alex Guest')
        self.assertEqual(contact.email, 'alex@example.com')
        self.assertEqual(contact.phone_number, '+254712345678')
        self.assertEqual(contact.subject, 'Room reservation')
        self.assertEqual(contact.message, 'I would like to ask about availability.')

    def test_invalid_phone_and_duplicate_email_are_rejected(self):
        invalid_phone = dict(self.payload, phone_number='call me')
        response = self.post_contact(invalid_phone)
        self.assertEqual(response.status_code, 400)
        self.assertIn('phone_number', response.json()['errors'])

        Contacts.objects.create(
            full_name='Existing Contact',
            email='alex@example.com',
            phone_number='0712345678',
            inquery_type='rooms',
            subject='Existing request',
            message='Already sent',
        )
        response = self.post_contact(self.payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.json()['errors'])
        self.assertEqual(Contacts.objects.count(), 1)
