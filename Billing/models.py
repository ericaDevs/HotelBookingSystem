# payments/models.py
import uuid
from django.db import models

class PaymentTransaction(models.Model):
    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("SUCCESS", "Success"),
        ("FAILED", "Failed"),
    ]

    external_reference = models.CharField(max_length=50, unique=True, default=uuid.uuid4)
    phone_number = models.CharField(max_length=15)
    amount = models.PositiveIntegerField()  # Must be a whole integer
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="PENDING")
    checkout_request_id = models.CharField(max_length=100, blank=True)
    mpesa_receipt = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.external_reference} - {self.status}"