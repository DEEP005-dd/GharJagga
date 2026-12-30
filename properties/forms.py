from django import forms
from django.core.exceptions import ValidationError

from .models import (
    ListingType,
    Property,
    PropertyCategory,
    PropertyInquiry,
    PropertyReport,
    ReportReason,
    ReportStatus,
)

NEPAL_PROVINCE_CHOICES = [
    ("", "All Provinces"),
    ("Koshi", "Koshi Province"),
    ("Madhesh", "Madhesh Province"),
    ("Bagmati", "Bagmati Province"),
    ("Gandaki", "Gandaki Province"),
    ("Lumbini", "Lumbini Province"),
    ("Karnali", "Karnali Province"),
    ("Sudurpashchim", "Sudurpashchim Province"),
]

SORT_CHOICES = [
    ("newest", "Newest First"),
    ("price_asc", "Lowest Price"),
    ("price_desc", "Highest Price"),
]


class PropertyForm(forms.ModelForm):
    listing_type = forms.ChoiceField(
        choices=ListingType.choices,
        initial=ListingType.SALE,
        widget=forms.RadioSelect,
    )
    category = forms.ChoiceField(
        choices=PropertyCategory.choices,
        initial=PropertyCategory.HOUSES,
    )
    pinned_location = forms.CharField(
        max_length=255,
        required=True,
        label="Location",
        widget=forms.TextInput(
            attrs={
                "placeholder": "Search or click the map to pin a location (e.g. Jhamsikhel, Lalitpur)",
            }
        ),
    )
    land_area = forms.CharField(
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "e.g. 4 Aana 2 Paisa or 1,450 sq. ft."}),
    )
    rental_property_type = forms.ChoiceField(
        required=False,
        label="Apartment or House",
        choices=[
            ("", "Select Apartment or House"),
            ("Apartment", "Apartment"),
            ("House", "House"),
        ],
    )

    class Meta:
        model = Property
        fields = (
            "title",
            "listing_type",
            "category",
            "price",
            "pinned_location",
            "province",
            "district",
            "municipality",
            "address",
            "latitude",
            "longitude",
            "land_area",
            "area_sqft",
            "rental_property_type",
            "kitchens",
            "bedrooms",
            "bathrooms",
            "road_access",
            "facilities",
            "description",
        )
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Modern 2.5 Storey House in Jhamsikhel"}),
            "price": forms.NumberInput(attrs={"placeholder": "e.g. 28500000", "min": "1", "step": "1"}),
            "province": forms.HiddenInput(),
            "district": forms.HiddenInput(),
            "municipality": forms.HiddenInput(),
            "address": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Add a message or landmark note (e.g. 200m inside Patan Dhoka, opposite Nepal Bank)...",
                }
            ),
            "latitude": forms.HiddenInput(),
            "longitude": forms.HiddenInput(),
            "area_sqft": forms.NumberInput(attrs={"placeholder": "e.g. 1540", "min": "0", "step": "0.01"}),
            "kitchens": forms.NumberInput(attrs={"min": "0", "placeholder": "e.g. 1"}),
            "bedrooms": forms.NumberInput(attrs={"min": "0", "value": "0"}),
            "bathrooms": forms.NumberInput(attrs={"min": "0", "value": "0"}),
            "road_access": forms.TextInput(attrs={"placeholder": "e.g. 16 ft. Pitched Road"}),
            "facilities": forms.TextInput(
                attrs={"placeholder": "e.g. Parking, Water Supply, Electricity, Internet, Garden"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Describe surrounding facilities, facing direction, water supply, parking, and nearby landmarks...",
                }
            ),
        }

    def clean_title(self):
        title = self.cleaned_data.get("title", "").strip()
        if len(title) < 5:
            raise ValidationError("Property title must be at least 5 characters.")
        return title

    def clean_pinned_location(self):
        loc = self.cleaned_data.get("pinned_location", "").strip()
        if len(loc) < 2 or loc == "Resolving pinned place...":
            raise ValidationError("Please search or pin a valid location on the map.")
        return loc

    def clean_price(self):
        price = self.cleaned_data.get("price")
        if price is None or price <= 0:
            raise ValidationError("Please enter a valid price in NPR greater than 0.")
        return price

    def clean_latitude(self):
        lat = self.cleaned_data.get("latitude")
        if lat is None or not (-90 <= float(lat) <= 90):
            raise ValidationError("Latitude must be between -90 and 90.")
        return lat

    def clean_longitude(self):
        lng = self.cleaned_data.get("longitude")
        if lng is None or not (-180 <= float(lng) <= 180):
            raise ValidationError("Longitude must be between -180 and 180.")
        return lng

    def clean(self):
        cleaned = super().clean()
        listing_type = cleaned.get("listing_type")
        if listing_type == ListingType.RENT:
            rental_type = (cleaned.get("rental_property_type") or "").strip()
            if not rental_type:
                self.add_error("rental_property_type", "Please select Apartment or House.")
            else:
                cleaned["land_area"] = rental_type
            cleaned["area_sqft"] = None
        else:
            land_area = (cleaned.get("land_area") or "").strip()
            if not land_area:
                self.add_error("land_area", "Land area is required for sale listings.")
            else:
                cleaned["land_area"] = land_area
            cleaned["rental_property_type"] = ""
            cleaned["kitchens"] = None
        return cleaned

    def save(self, commit=True):
        prop = super().save(commit=False)
        parts = [p.strip() for p in (prop.pinned_location or "").split(",") if p.strip()]
        if not prop.city and parts:
            prop.city = (parts[1] if len(parts) > 1 else parts[0])[:100]
        if not prop.municipality and parts:
            prop.municipality = parts[0][:120]
        if not prop.district and len(parts) > 1:
            prop.district = parts[1][:100]
        if not prop.province and len(parts) > 2:
            prop.province = parts[-1][:100]
        if commit:
            prop.save()
        return prop


class PropertySearchForm(forms.Form):
    q = forms.CharField(
        required=False,
        max_length=120,
        label="Keyword",
        widget=forms.TextInput(attrs={"placeholder": "Title, keyword, or landmark"}),
    )
    category = forms.ChoiceField(
        required=False,
        choices=[("", "All Categories"), *PropertyCategory.choices],
    )
    listing_type = forms.ChoiceField(
        required=False,
        choices=[("", "All Types"), *ListingType.choices],
    )
    province = forms.ChoiceField(
        required=False,
        choices=NEPAL_PROVINCE_CHOICES,
    )
    district = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Kathmandu, Morang, Kaski"}),
    )
    municipality = forms.CharField(
        required=False,
        max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Lalitpur, Damak, Pokhara"}),
    )
    location = forms.CharField(
        required=False,
        max_length=120,
        widget=forms.TextInput(attrs={"placeholder": "Any city or area"}),
    )
    min_price = forms.DecimalField(
        required=False,
        min_value=0,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"placeholder": "Min NPR", "min": "0", "step": "1000"}),
    )
    max_price = forms.DecimalField(
        required=False,
        min_value=0,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"placeholder": "Max NPR", "min": "0", "step": "1000"}),
    )
    area = forms.CharField(
        required=False,
        max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "e.g. 4 Aana, Kattha, sq. ft."}),
    )
    min_area_sqft = forms.DecimalField(
        required=False,
        min_value=0,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"placeholder": "Min sq. ft.", "min": "0"}),
    )
    road_access = forms.CharField(
        required=False,
        max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Pitched, 16 ft"}),
    )
    bedrooms = forms.IntegerField(
        required=False,
        min_value=0,
        widget=forms.NumberInput(attrs={"placeholder": "Min beds", "min": "0"}),
    )
    sort = forms.ChoiceField(
        required=False,
        choices=SORT_CHOICES,
        initial="newest",
    )

    def clean(self):
        cleaned = super().clean()
        min_p = cleaned.get("min_price")
        max_p = cleaned.get("max_price")
        if min_p is not None and max_p is not None and min_p > max_p:
            self.add_error("max_price", "Maximum price must be greater than or equal to minimum price.")
        return cleaned


class PropertyInquiryForm(forms.ModelForm):
    class Meta:
        model = PropertyInquiry
        fields = ("name", "email", "phone", "message")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Your full name"}),
            "email": forms.EmailInput(attrs={"placeholder": "you@example.com"}),
            "phone": forms.TextInput(attrs={"placeholder": "+977 98XXXXXXXX"}),
            "message": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Hi, I am interested in this property. When can I schedule a visit?",
                }
            ),
        }


class PropertyReportForm(forms.ModelForm):
    class Meta:
        model = PropertyReport
        fields = ("reason", "details")
        widgets = {
            "details": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Explain why you are reporting this listing (required for 'Other Concerns')...",
                }
            ),
        }

    def clean(self):
        cleaned = super().clean()
        reason = cleaned.get("reason")
        details = (cleaned.get("details") or "").strip()
        cleaned["details"] = details
        if reason == ReportReason.OTHER and not details:
            self.add_error("details", "Please describe your concern when selecting 'Other Concerns'.")
        return cleaned


class PropertyReportReviewForm(forms.ModelForm):
    LISTING_ACTION_CHOICES = [
        ("", "Keep listing status unchanged"),
        ("hide", "Hide / Unapprove reported listing"),
        ("approve", "Restore / Approve reported listing"),
    ]

    listing_action = forms.ChoiceField(
        required=False,
        choices=LISTING_ACTION_CHOICES,
    )

    class Meta:
        model = PropertyReport
        fields = ("status", "admin_notes")
        widgets = {
            "status": forms.Select(attrs={"class": "admin-select"}),
            "admin_notes": forms.Textarea(
                attrs={
                    "rows": 2,
                    "placeholder": "Add internal review notes or resolution details...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = ReportStatus.choices
