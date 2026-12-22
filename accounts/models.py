from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model using email as the primary login identifier."""

    email = models.EmailField(unique=True)
    currency_symbol = models.CharField(max_length=8, default="₹")
    phone = models.CharField(max_length=20, blank=True)
    bio = models.CharField(max_length=240, blank=True)
    avatar_color = models.CharField(max_length=16, default="#6366f1")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        ordering = ["-date_joined"]

    def __str__(self) -> str:
        return self.email
