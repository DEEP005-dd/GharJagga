from django import forms
from django.core.exceptions import ValidationError

from .models import ListingType, Property, PropertyCategory

NEPAL_CITY_CHOICES = [
    ("", "Select city / district"),
    ("Kathmandu", "Kathmandu"),
    ("Lalitpur", "Lalitpur"),
    ("Bhaktapur", "Bhaktapur"),
    ("Pokhara", "Pokhara"),
    ("Chitwan", "Chitwan"),
    ("Biratnagar", "Biratnagar"),
    ("Butwal", "Butwal"),
    ("Dharan", "Dharan"),
    ("Morang", "Morang"),
    ("Itahari", "Itahari"),
]


class PropertyForm(forms.ModelForm):
    city = forms.ChoiceField(choices=NEPAL_CITY_CHOICES)
    listing_type = forms.ChoiceField(
        choices=ListingType.choices,
        initial=ListingType.SALE,
        widget=forms.RadioSelect,
    )
    category = forms.ChoiceField(
        choices=PropertyCategory.choices,
        initial=PropertyCategory.HOUSES,
    )
    document_title = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "e.g. Lalpurja / Land Ownership Certificate"}),
    )

    class Meta:
        model = Property
        fields = (
            "title",
            "listing_type",
            "category",
            "price",
            "city",
            "address",
            "latitude",
            "longitude",
            "land_area",
            "area_sqft",
            "bedrooms",
            "bathrooms",
            "road_access",
            "description",
        )
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "e.g. Modern 2.5 Storey House in Jhamsikhel"}),
            "price": forms.NumberInput(attrs={"placeholder": "e.g. 28500000", "min": "1", "step": "1"}),
            "address": forms.TextInput(attrs={"placeholder": "e.g. Ward 3, Jhamsikhel, near British School"}),
            "latitude": forms.NumberInput(attrs={"step": "0.000001", "placeholder": "27.717200"}),
            "longitude": forms.NumberInput(attrs={"step": "0.000001", "placeholder": "85.324000"}),
            "land_area": forms.TextInput(attrs={"placeholder": "e.g. 4 Aana 2 Paisa or 1,450 sq. ft."}),
            "area_sqft": forms.NumberInput(attrs={"placeholder": "e.g. 1540", "min": "0", "step": "0.01"}),
            "bedrooms": forms.NumberInput(attrs={"min": "0", "value": "0"}),
            "bathrooms": forms.NumberInput(attrs={"min": "0", "value": "0"}),
            "road_access": forms.TextInput(attrs={"placeholder": "e.g. 16 ft. Pitched Road"}),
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
