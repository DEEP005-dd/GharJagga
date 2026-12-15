import io
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserRole

from .models import ListingType, Property, PropertyCategory, PropertyDocument, PropertyImage, PropertyStatus

User = get_user_model()
TEMP_MEDIA = tempfile.mkdtemp()


def _make_test_image(name="house.png"):
    buf = io.BytesIO()
    Image.new("RGB", (60, 60), color=(143, 45, 6)).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class SellerAddPropertyTests(TestCase):
    """Verify the multi-step Seller Add Property workflow, permissions, and DB persistence."""

    def setUp(self):
        self.password = "StrongPass!2026"
        self.buyer = User.objects.create_user(
            email="buyer_prop@gharjagga.test",
            full_name="Buyer Test",
            phone_number="9800000010",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.seller = User.objects.create_user(
            email="seller_prop@gharjagga.test",
            full_name="Seller Test",
            phone_number="9800000011",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )

    def test_requires_seller_role(self):
        url = reverse("accounts:seller_add_property")
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_get_wizard_renders_five_steps_and_leaflet_map(self):
        self.client.force_login(self.seller)
        res = self.client.get(reverse("accounts:seller_add_property"), {"title": "Patan Bungalow"})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Patan Bungalow")
        self.assertContains(res, "property-leaflet-map")
        self.assertContains(res, "leaflet.js")
        self.assertContains(res, "Property Info")
        self.assertContains(res, "Location &amp; Map")
        self.assertContains(res, "Specs &amp; Photos")
        self.assertContains(res, "Documents")
        self.assertContains(res, "Review Listing")

    def test_post_creates_property_images_documents_and_updates_seller_dashboard(self):
        self.client.force_login(self.seller)
        img = _make_test_image("front.png")
        doc = SimpleUploadedFile("lalpurja.pdf", b"%PDF-1.4 sample", content_type="application/pdf")

        res = self.client.post(
            reverse("accounts:seller_add_property"),
            {
                "title": "Modern 2.5 Storey House in Jhamsikhel",
                "listing_type": ListingType.SALE,
                "category": PropertyCategory.HOUSES,
                "price": "28500000",
                "city": "Lalitpur",
                "address": "Ward 3, Jhamsikhel",
                "latitude": "27.678900",
                "longitude": "85.311200",
                "land_area": "4 Aana",
                "area_sqft": "1650",
                "bedrooms": "4",
                "bathrooms": "3",
                "road_access": "16 ft. Pitched Road",
                "description": "Sunlit corner house with garden and parking.",
                "document_title": "Lalpurja Copy",
                "images": img,
                "documents": doc,
            },
        )
        self.assertRedirects(res, reverse("accounts:seller_dashboard"))

        prop = Property.objects.get(owner=self.seller)
        self.assertEqual(prop.title, "Modern 2.5 Storey House in Jhamsikhel")
        self.assertEqual(prop.status, PropertyStatus.PENDING)
        self.assertEqual(PropertyImage.objects.filter(property=prop, is_primary=True).count(), 1)
        self.assertEqual(PropertyDocument.objects.filter(property=prop, title="Lalpurja Copy").count(), 1)

        dash_res = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        cards = {c["label"]: c["value"] for c in dash_res.context["summary_cards"]}
        self.assertEqual(cards["Total Property Listings"], 1)
        self.assertEqual(cards["Pending Approval Listings"], 1)
        self.assertEqual(cards["Available Properties"], 0)
        self.assertEqual(dash_res.context["uploaded_documents_count"], 1)
        self.assertContains(dash_res, "Modern 2.5 Storey House in Jhamsikhel")

    def test_invalid_post_rejects_bad_upload_and_preserves_zero_records(self):
        self.client.force_login(self.seller)
        bad_img = SimpleUploadedFile("virus.exe", b"MZ", content_type="application/octet-stream")

        res = self.client.post(
            reverse("accounts:seller_add_property"),
            {
                "title": "Valid Title Property",
                "listing_type": ListingType.SALE,
                "category": PropertyCategory.LAND,
                "price": "15000000",
                "city": "Kathmandu",
                "address": "Budhanilkantha",
                "latitude": "27.770000",
                "longitude": "85.360000",
                "land_area": "6 Aana",
                "description": "Nice residential plot.",
                "images": bad_img,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Property.objects.count(), 0)
