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
    bedrooms = models.PositiveIntegerField(default=0)
    bathrooms = models.PositiveIntegerField(default=0)
    road_access = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=255, blank=True)
    pinned_location = models.CharField(max_length=255, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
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
    def location(self):
        if self.pinned_location:
            return self.pinned_location
        if self.address and self.city:
            return f"{self.address}, {self.city}"
        return self.address or self.city

    def get_absolute_url(self):
        return reverse("properties:detail", kwargs={"pk": self.pk})

    def __str__(self):
        return f"{self.title} ({self.city})"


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

    def get_absolute_url(self):
        return reverse("properties:detail", kwargs={"pk": self.pk})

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

    def get_absolute_url(self):
        return reverse("properties:detail", kwargs={"pk": self.pk})

    def __str__(self):
        return self.title or f"Document for {self.property.title}"
