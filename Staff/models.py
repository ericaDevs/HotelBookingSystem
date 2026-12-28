from django.db import models

# Create your models here.
class Users(models.Model):
    fullname = models.CharField(max_length = 100)
    username = models.CharField(max_length = 100, unique=True)
    email = models.EmailField()
    phone = models.CharField(max_length = 15)
    role = models.CharField(max_length = 100)
    password = models.CharField(max_length = 128)

    def __str__(self):
        return self.username
