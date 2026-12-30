from django.conf import settings
from django.db import models
from django.urls import reverse


class ListingType(models.TextChoices):
    SALE = "sale", "For Sale"
    RENT = "rent", "For Rent"


class PropertyCategory(models.TextChoices):
    HOUSES = "houses", "Houses"
    LAND = "land", "Land"
    APARTMENTS = "apartments", "Apartments"
    FLATS = "flats", "Flats"
    ROOMS = "rooms", "Rooms"


class PropertyStatus(models.TextChoices):
    PENDING = "pending", "Pending Approval"
    AVAILABLE = "available", "Available"
    SOLD = "sold", "Sold"
    REJECTED = "rejected", "Rejected"


class Property(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="properties",
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_properties",
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    listing_type = models.CharField(
        max_length=10,
        choices=ListingType.choices,
        default=ListingType.SALE,
    )
    category = models.CharField(
        max_length=20,
        choices=PropertyCategory.choices,
        default=PropertyCategory.HOUSES,
    )
    price = models.DecimalField(max_digits=14, decimal_places=2)
    land_area = models.CharField(max_length=80)
    area_sqft = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    rental_property_type = models.CharField(max_length=40, blank=True)
    kitchens = models.PositiveIntegerField(null=True, blank=True)
    bedrooms = models.PositiveIntegerField(default=0)
    bathrooms = models.PositiveIntegerField(default=0)
    road_access = models.CharField(max_length=100, blank=True)
    facilities = models.CharField(max_length=255, blank=True)
    province = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    municipality = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=255, blank=True)
    pinned_location = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    is_approved = models.BooleanField(default=True)
    status = models.CharField(
        max_length=20,
        choices=PropertyStatus.choices,
        default=PropertyStatus.AVAILABLE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Properties"

    @property
    def is_public(self):
        return self.is_approved and self.status == PropertyStatus.AVAILABLE

    @property
    def primary_image_url(self):
        primary = self.images.filter(is_primary=True).first() or self.images.first()
        return primary.image.url if primary and primary.image else ""

    @property
    def price_display(self):
        try:
            return f"{int(self.price):,}"
        except (TypeError, ValueError):
            return str(self.price)

    @property
    def property_type(self):
        return self.get_category_display()

    @property
    def facilities_list(self):
        return [f.strip() for f in (self.facilities or "").split(",") if f.strip()]

    @property
    def location(self):
        if self.pinned_location:
            return self.pinned_location
        parts = [p for p in (self.municipality, self.district, self.province) if p]
        if parts:
            return ", ".join(parts)
        if self.address and self.city:
            return f"{self.address}, {self.city}"
        return self.address or self.city

    @property
    def full_location(self):
        parts = [
            p
            for p in (
                self.pinned_location,
                self.municipality,
                self.district,
                self.province,
                self.address,
            )
            if p
        ]
        seen = []
        for p in parts:
            if p.lower() not in {s.lower() for s in seen}:
                seen.append(p)
        return " • ".join(seen) or self.city

    def get_absolute_url(self):
        return reverse("properties:detail", kwargs={"pk": self.pk})

    def __str__(self):
        return f"{self.title} ({self.city or self.district})"


class PropertyImage(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="properties/images/")
    is_primary = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "id"]

    def __str__(self):
        return f"Image for {self.property.title}"


class PropertyDocument(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    document = models.FileField(upload_to="properties/documents/")
    title = models.CharField(max_length=150, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.title or f"Document for {self.property.title}"


class Favorite(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favorite_properties",
    )
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="favorited_by",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "property")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} -> {self.property}"


class PropertyInquiry(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="inquiries",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_inquiries",
    )
    name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=25)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Property Inquiries"

    def __str__(self):
        return f"Inquiry on {self.property.title} by {self.name}"


class ReportReason(models.TextChoices):
    MISLEADING = "misleading", "Misleading Listing"
    INCORRECT_INFO = "incorrect_info", "Incorrect Property Information"
    DUPLICATE = "duplicate", "Duplicate Listing"
    SUSPICIOUS = "suspicious", "Suspicious Listing"
    INAPPROPRIATE = "inappropriate", "Inappropriate Content"
    OTHER = "other", "Other Concerns"


class ReportStatus(models.TextChoices):
    PENDING = "pending", "Pending Review"
    UNDER_REVIEW = "under_review", "Under Review"
    RESOLVED = "resolved", "Resolved"
    DISMISSED = "dismissed", "Dismissed"


class PropertyReport(models.Model):
    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="reports",
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="property_reports",
    )
    reason = models.CharField(max_length=30, choices=ReportReason.choices, default=ReportReason.MISLEADING)
    details = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=ReportStatus.choices,
        default=ReportStatus.PENDING,
    )
    admin_notes = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_property_reports",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Report ({self.get_reason_display()}) [{self.get_status_display()}] on {self.property.title}"
