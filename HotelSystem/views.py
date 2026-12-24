from datetime import timedelta

from django.shortcuts import render
from django.utils import timezone
from Properties.models import Rooms
from Reservations.availability import add_current_availability
from Admin.models import Contacts
from .reviews import get_google_reviews


# Create your views here.
def home(request):
    today = timezone.localdate()
    rooms = add_current_availability(
        Rooms.objects
        .prefetch_related('images')
        .order_by('room_number'),
        today,
    )
    google_reviews_data = get_google_reviews(limit=6)
    return render(
        request,
        'index.html',
        {
            'rooms': rooms,
            'today': today,
            'check_out_default': today + timedelta(days=3),
            'check_out_min': today + timedelta(days=1),
            'google_reviews': google_reviews_data['reviews'],
            'google_rating': google_reviews_data['rating'],
            'google_review_count': google_reviews_data['total_reviews'],
            'google_maps_url': google_reviews_data['maps_url'],
        },
    )


def about(request):
    return render(request, 'about.html')


def get_contact_submissions():
    return Contacts.objects.order_by("-pk")


def contact(request):
    contacts = get_contact_submissions()
    total_contacts = contacts.count()
    return render(
        request,
        "contacts.html",
        {"contacts": contacts, "total_contacts": total_contacts},
    )