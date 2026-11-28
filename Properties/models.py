from django.db import models

# Create your models here.
class Rooms(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = 'Available', 'Available'
        OCCUPIED = 'Occupied', 'Occupied'
        UNAVAILABLE = 'Unavailable', 'Unavailable'

    room_number = models.CharField(unique=True, max_length = 12)
    room_category = models.CharField(max_length=50)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    beds = models.CharField(max_length = 20, blank = False, default = 1)
    adults = models.CharField(max_length = 10, default = 1)
    status = models.CharField(
        choices=Status.choices,
        default=Status.AVAILABLE,
        max_length=20,
    )
    date_created = models.DateTimeField(auto_now_add = True)
    
    def __str__(self):
        return f"Room {self.room_number}"


class RoomImage(models.Model):
    room = models.ForeignKey(
        Rooms,
        on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.ImageField(upload_to='room_images/')
    caption = models.CharField(max_length=120, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ('position', 'pk')

    def __str__(self):
        return f"Image for {self.room}"