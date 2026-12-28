# payments/models.py
from pickle import FALSE
from random import choices
from django.db.models.fields.related import ForeignKey
import uuid
from django.db import models, transaction


class Payments(models.Model):
    payment_id = models.AutoField(primary_key=True)
    phone_number = models.CharField(max_length=15)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_date = models.DateTimeField(auto_now_add=True)
    payment_method = models.CharField(max_length=50)
    guest = models.ForeignKey("Reservations.Guests", on_delete=models.CASCADE)
    transaction = models.OneToOneField(
        "PaymentTransaction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payment_record",
    )
    category = models.CharField(
        max_length=16,
        choices=[("room", "Room"), ("food", "Food"), ("other", "Other")],
        default="other",
    )



class PaymentTransaction(models.Model):
    CATEGORY_CHOICES = [
        ("room", "Room"),
        ("food", "Food"),
        ("other", "Other"),
    ]
    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("SUCCESS", "Success"),
        ("FAILED", "Failed"),
    ]

    external_reference = models.CharField(max_length=50, unique=True, default=uuid.uuid4)
    phone_number = models.CharField(max_length=15)
    amount = models.PositiveIntegerField()  # Must be a whole integer
    category = models.CharField(max_length=16, choices=CATEGORY_CHOICES, default="room")
    guest = models.ForeignKey(
        "Reservations.Guests",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payment_transactions",
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="PENDING")
    checkout_request_id = models.CharField(max_length=100, blank=True)
    mpesa_receipt = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.external_reference} - {self.status}"



class Receipt (models.Model):
    EVENT_CHOICES = [
        ("BOOKING CONFIRMED", "Booking confirmed"),
        ("PAYMENT RECEIVED", "Payment received"),
        ("CHECKING IN", "Checking in"),
        ("CHECKING OUT", "Checking out")
    ]

    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("SENT", "Sent"),
        ("FAILED", "Failed")
    ]



    receipt_number = models.CharField(max_length = 16, unique = True)
    guest = models.ForeignKey('Reservations.Guests', on_delete=models.CASCADE, null = True, blank = True)
    transaction = models.ForeignKey("PaymentTransaction", on_delete=models.CASCADE, null = True, blank = True)
    sent_to = models.EmailField()
    amount = models.DecimalField(max_digits = 10, decimal_places = 2)
    event_type = models.CharField(choices = EVENT_CHOICES, blank = False, max_length = 120)
    status = models.CharField(max_length = 100, choices = STATUS_CHOICES, blank = False)
    sent_at = models.DateTimeField(null = True, blank = True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.receipt_number
