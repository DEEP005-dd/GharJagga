import os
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

    # Soft ban / suspension fields
    is_suspended = models.BooleanField(default=False)
    suspended_until = models.DateTimeField(null=True, blank=True)
    suspension_reason = models.TextField(blank=True)
    suspension_improvements = models.TextField(blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="suspended_users",
    )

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
    def is_currently_suspended(self):
        if not self.is_suspended:
            return False
        if self.suspended_until and timezone.now() >= self.suspended_until:
            return False
        return True

    def check_and_lift_expired_suspension(self):
        """Automatically clear an expired temporary suspension in the database."""
        if self.is_suspended and self.suspended_until and timezone.now() >= self.suspended_until:
            self.lift_suspension()
            return True
        return False

    def suspend_account(self, admin_user, until_dt, reason, improvements):
        self.is_suspended = True
        self.suspended_until = until_dt
        self.suspension_reason = (reason or "").strip()
        self.suspension_improvements = (improvements or "").strip()
        self.suspended_at = timezone.now()
        self.suspended_by = admin_user
        self.save(
            update_fields=[
                "is_suspended",
                "suspended_until",
                "suspension_reason",
                "suspension_improvements",
                "suspended_at",
                "suspended_by",
            ]
        )

    def lift_suspension(self):
        self.is_suspended = False
        self.suspended_until = None
        self.suspension_reason = ""
        self.suspension_improvements = ""
        self.suspended_at = None
        self.suspended_by = None
        self.save(
            update_fields=[
                "is_suspended",
                "suspended_until",
                "suspension_reason",
                "suspension_improvements",
                "suspended_at",
                "suspended_by",
            ]
        )

    def get_suspension_context(self):
        if not self.is_currently_suspended:
            return None
        until_display = (
            timezone.localtime(self.suspended_until).strftime("%b %d, %Y at %I:%M %p")
            if self.suspended_until
            else "Further notice"
        )
        return {
            "until_display": until_display,
            "reason": self.suspension_reason or "Policy violation reported by administration.",
            "improvements": self.suspension_improvements
            or "Review platform guidelines and resolve listing compliance issues before signing in again.",
        }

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

    @property
    def seller_verification_status(self):
        if self.is_verified:
            return "verified"
        if self.seller_verification_requests.filter(status="pending").exists():
            return "pending"
        return "not_verified"

    @property
    def seller_verification_status_label(self):
        labels = {
            "verified": "Verified",
            "pending": "Pending",
            "not_verified": "Not Verified",
        }
        return labels[self.seller_verification_status]

    def get_seller_verification_summary(self):
        """Return full 3-state verification status and attempt history for a seller."""
        history = list(
            self.seller_verification_requests.select_related("reviewed_by").order_by("-created_at")
        )
        pending_request = next((r for r in history if r.status == SellerVerificationStatus.PENDING), None)
        rejected_requests = [r for r in history if r.status == SellerVerificationStatus.REJECTED]
        approved_request = next((r for r in history if r.status == SellerVerificationStatus.APPROVED), None)
        latest_request = history[0] if history else None
        latest_rejected = rejected_requests[0] if rejected_requests else None

        attempts_used = len(rejected_requests)
        max_attempts = SellerVerificationRequest.MAX_ATTEMPTS
        remaining_attempts = max(0, max_attempts - attempts_used)

        if self.is_verified:
            status = "verified"
            label = "Verified"
        elif pending_request is not None:
            status = "pending"
            label = "Pending"
        else:
            status = "not_verified"
            label = "Not Verified"

        is_permanently_locked = (not self.is_verified) and (attempts_used >= max_attempts)
        can_submit = (
            self.role == UserRole.SELLER
            and not self.is_verified
            and pending_request is None
            and not is_permanently_locked
        )

        return {
            "status": status,
            "label": label,
            "attempts_used": attempts_used,
            "max_attempts": max_attempts,
            "remaining_attempts": remaining_attempts,
            "is_verified": status == "verified",
            "is_pending": status == "pending",
            "is_not_verified": status == "not_verified",
            "is_permanently_locked": is_permanently_locked,
            "can_submit": can_submit,
            "pending_request": pending_request,
            "approved_request": approved_request,
            "latest_request": latest_request,
            "latest_rejected": latest_rejected,
            "history": history,
        }

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"


class SellerVerificationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


def seller_verification_upload_to(instance, filename):
    _, ext = os.path.splitext(filename or "")
    ext = ext.lower()[:10]
    return f"seller_verification/{instance.seller_id}/{uuid.uuid4().hex}{ext}"


class SellerVerificationRequest(models.Model):
    """Seller identity & credential verification submission with audit trail and 3-attempt cap."""

    MAX_ATTEMPTS = 3

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    seller = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="seller_verification_requests",
    )
    attempt_number = models.PositiveSmallIntegerField(default=1)

    full_legal_name = models.CharField(max_length=150)
    date_of_birth = models.DateField()
    id_document = models.FileField(upload_to=seller_verification_upload_to)
    professional_certifications = models.FileField(
        upload_to=seller_verification_upload_to,
        blank=True,
        null=True,
    )
    experience_certificates = models.FileField(
        upload_to=seller_verification_upload_to,
        blank=True,
        null=True,
    )
    verification_notes = models.TextField()

    status = models.CharField(
        max_length=20,
        choices=SellerVerificationStatus.choices,
        default=SellerVerificationStatus.PENDING,
        db_index=True,
    )
    rejection_reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_seller_verifications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["seller", "status"]),
            models.Index(fields=["status", "-created_at"]),
        ]

    IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

    @property
    def id_document_name(self):
        return os.path.basename(self.id_document.name) if self.id_document else ""

    @property
    def id_document_is_image(self):
        return bool(
            self.id_document
            and self.id_document.name
            and os.path.splitext(self.id_document.name)[1].lower() in self.IMAGE_EXTENSIONS
        )

    @property
    def id_document_is_pdf(self):
        return bool(
            self.id_document
            and self.id_document.name
            and os.path.splitext(self.id_document.name)[1].lower() == ".pdf"
        )

    @property
    def professional_certifications_name(self):
        return os.path.basename(self.professional_certifications.name) if self.professional_certifications else ""

    @property
    def professional_certifications_is_image(self):
        return bool(
            self.professional_certifications
            and self.professional_certifications.name
            and os.path.splitext(self.professional_certifications.name)[1].lower() in self.IMAGE_EXTENSIONS
        )

    @property
    def experience_certificates_name(self):
        return os.path.basename(self.experience_certificates.name) if self.experience_certificates else ""

    @property
    def experience_certificates_is_image(self):
        return bool(
            self.experience_certificates
            and self.experience_certificates.name
            and os.path.splitext(self.experience_certificates.name)[1].lower() in self.IMAGE_EXTENSIONS
        )

    def __str__(self):
        return f"Verification #{self.attempt_number} - {self.seller.display_name} ({self.get_status_display()})"


class NotificationCategory(models.TextChoices):
    VERIFICATION = "verification", "Verification"
    INQUIRY = "inquiry", "Inquiry"
    MESSAGE = "message", "Message"
    REPORT = "report", "Moderation & Reports"
    ACCOUNT = "account", "Account"
    SYSTEM = "system", "System"


class NotificationLevel(models.TextChoices):
    INFO = "info", "Info"
    SUCCESS = "success", "Success"
    WARNING = "warning", "Warning"
    ERROR = "error", "Error"


class Notification(models.Model):
    """In-web notification delivered to an authenticated marketplace user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    category = models.CharField(
        max_length=24,
        choices=NotificationCategory.choices,
        default=NotificationCategory.SYSTEM,
        db_index=True,
    )
    level = models.CharField(
        max_length=16,
        choices=NotificationLevel.choices,
        default=NotificationLevel.INFO,
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    target_url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
            models.Index(fields=["recipient", "-created_at"]),
        ]

    def mark_read(self):
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            self.save(update_fields=["is_read", "read_at"])

    def mark_unread(self):
        if self.is_read:
            self.is_read = False
            self.read_at = None
            self.save(update_fields=["is_read", "read_at"])

    def __str__(self):
        return f"Notification to {self.recipient.display_name}: {self.title}"
