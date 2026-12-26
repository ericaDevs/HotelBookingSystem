from django.db import models
from Properties.models import Rooms

# Create your models here.
class Guests(models.Model):
    class BookingStatus(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
        CONFIRMED = "CONFIRMED", "Confirmed"
        CHECKED_IN = "CHECKED_IN", "Check in"
        CHECKED_OUT = "CHECKED_OUT", "Check out"
        CANCELLED = "CANCELLED", "Cancelled"

    full_name = models.CharField(max_length=50)
    Id_no = models.CharField(max_length=12)
    email = models.EmailField()
    phone_number = models.CharField(max_length=15)
    county_of_origin = models.CharField(max_length=50)
    country = models.CharField(max_length=50)
    check_in_date = models.DateField()
    check_out_date = models.DateField()
    booking_status = models.CharField(
        max_length=20,
        choices=BookingStatus.choices,
        default=BookingStatus.CONFIRMED,
    )
    room = models.ForeignKey(
        Rooms,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reservations',
    )


    def __str__(self):
        return self.full_name