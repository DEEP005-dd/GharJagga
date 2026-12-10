import uuid
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone


class UserRole(models.TextChoices):
    BUYER = "buyer", "Buyer"
    SELLER = "seller", "Seller"
    AGENT = "agent", "Agent"
    ADMIN = "admin", "Admin"


class CustomUserManager(BaseUserManager):
    """Custom manager ensuring email normalization and Admin role for superusers."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        username = extra_fields.pop("username", None) or self._generate_username(email)
        user = self.model(email=email, username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", UserRole.ADMIN)
        extra_fields.setdefault("full_name", "Gharjagga Administrator")
        extra_fields.setdefault("phone_number", "0000000000")
        extra_fields.setdefault("terms_accepted", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email=email, password=password, **extra_fields)

    def _generate_username(self, email):
        base = email.split("@")[0][:24] or "user"
        candidate = base
        while self.model.objects.filter(username__iexact=candidate).exists():
            candidate = f"{base[:18]}_{uuid.uuid4().hex[:5]}"
        return candidate


class User(AbstractUser):
    """Custom user model for Gharjagga supporting Buyer, Seller, Agent, and Admin roles."""

    Role = UserRole

    full_name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=20)
    role = models.CharField(
        max_length=20,
        choices=UserRole.choices,
        default=UserRole.BUYER,
    )
    profile_picture = models.ImageField(
        upload_to="profiles/",
        blank=True,
        null=True,
    )
    terms_accepted = models.BooleanField(default=False)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    is_verified = models.BooleanField(default=False)

    objects = CustomUserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "phone_number"]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if self.terms_accepted and not self.terms_accepted_at:
            self.terms_accepted_at = timezone.now()
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.full_name or self.username or self.email

    @property
    def initials(self):
        parts = [p for p in self.display_name.split() if p]
        if len(parts) >= 2:
            return (parts[0][0] + parts[-1][0]).upper()
        return self.display_name[:2].upper()

    def get_dashboard_url_name(self):
        role_map = {
            UserRole.BUYER: "accounts:buyer_dashboard",
            UserRole.SELLER: "accounts:seller_dashboard",
            UserRole.AGENT: "accounts:agent_dashboard",
            UserRole.ADMIN: "accounts:admin_dashboard",
        }
        if self.is_superuser:
            return "accounts:admin_dashboard"
        return role_map.get(self.role, "accounts:buyer_dashboard")

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"
