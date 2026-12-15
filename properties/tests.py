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
        self.assertContains(res, "Location Message / Note")
        self.assertContains(res, "Find on Map")
        self.assertNotContains(res, "City / District")
        self.assertNotContains(res, "Street / Locality / Ward")
        self.assertNotContains(res, ">Latitude<")
        self.assertNotContains(res, ">Longitude<")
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
                "pinned_location": "Jhamsikhel, Lalitpur, Bagmati Province",
                "address": "200m inside Patan Dhoka, near British School",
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
        self.assertRedirects(res, reverse("accounts:seller_listings"))

        prop = Property.objects.get(owner=self.seller)
        self.assertEqual(prop.title, "Modern 2.5 Storey House in Jhamsikhel")
        self.assertEqual(prop.pinned_location, "Jhamsikhel, Lalitpur, Bagmati Province")
        self.assertEqual(prop.city, "Lalitpur")
        self.assertEqual(prop.status, PropertyStatus.AVAILABLE)
        self.assertEqual(PropertyImage.objects.filter(property=prop, is_primary=True).count(), 1)
        self.assertEqual(PropertyDocument.objects.filter(property=prop, title="Lalpurja Copy").count(), 1)

        dash_res = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        cards = {c["label"]: c["value"] for c in dash_res.context["summary_cards"]}
        self.assertEqual(cards["Total Property Listings"], 1)
        self.assertEqual(cards["Pending Approval Listings"], 0)
        self.assertEqual(cards["Available Properties"], 1)
        self.assertEqual(dash_res.context["uploaded_documents_count"], 1)
        self.assertContains(dash_res, "Modern 2.5 Storey House in Jhamsikhel")

        # Immediately visible to buyers on Buyer Dashboard, Buy page, Home page, and Detail page
        self.client.force_login(self.buyer)
        buyer_dash = self.client.get(reverse("accounts:buyer_dashboard"))
        self.assertEqual(buyer_dash.status_code, 200)
        self.assertContains(buyer_dash, "Modern 2.5 Storey House in Jhamsikhel")

        buy_res = self.client.get(reverse("core:buy"), {"location": "Lalitpur", "category": "houses"})
        self.assertEqual(buy_res.status_code, 200)
        self.assertContains(buy_res, "Modern 2.5 Storey House in Jhamsikhel")

        home_res = self.client.get(reverse("core:home"))
        self.assertEqual(home_res.status_code, 200)
        self.assertContains(home_res, "Modern 2.5 Storey House in Jhamsikhel")

        detail_res = self.client.get(reverse("properties:detail", kwargs={"pk": prop.pk}))
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, "Modern 2.5 Storey House in Jhamsikhel")
        self.assertContains(detail_res, "detail-leaflet-map")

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
                "pinned_location": "Budhanilkantha, Kathmandu",
                "address": "Near Narayanthan Temple",
                "latitude": "27.770000",
                "longitude": "85.360000",
                "land_area": "6 Aana",
                "description": "Nice residential plot.",
                "images": bad_img,
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Property.objects.count(), 0)

    def test_manage_properties_split_view_edit_toggle_delete_and_isolation(self):
        prop = Property.objects.create(
            owner=self.seller,
            title="Damak Modern Villa",
            description="Spacious home near Thana Road.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=18500000,
            land_area="10 Kattha",
            bedrooms=4,
            bathrooms=3,
            city="Damak",
            pinned_location="Thana Road, Damak, Koshi Province",
            latitude="26.671849",
            longitude="87.701045",
            status=PropertyStatus.AVAILABLE,
        )
        other_seller = User.objects.create_user(
            email="other_seller@gharjagga.test",
            full_name="Other Seller",
            phone_number="9800000099",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )

        # Other seller cannot see, edit, toggle, or delete this property
        self.client.force_login(other_seller)
        other_list = self.client.get(reverse("accounts:seller_listings"))
        self.assertEqual(other_list.status_code, 200)
        self.assertNotContains(other_list, "Damak Modern Villa")
        self.assertEqual(
            self.client.get(reverse("accounts:seller_edit_property", kwargs={"pk": prop.pk})).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("accounts:seller_toggle_status", kwargs={"pk": prop.pk})).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("accounts:seller_delete_property", kwargs={"pk": prop.pk})).status_code,
            404,
        )

        # Owner sees split view + map data, can filter, toggle Sold, edit, and delete
        self.client.force_login(self.seller)
        list_res = self.client.get(reverse("accounts:seller_listings"))
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, "manage-properties-map")
        self.assertContains(list_res, "Damak Modern Villa")
        self.assertContains(list_res, "manage-map-data")

        toggle_res = self.client.post(
            reverse("accounts:seller_toggle_status", kwargs={"pk": prop.pk})
        )
        self.assertRedirects(toggle_res, reverse("accounts:seller_listings"))
        prop.refresh_from_db()
        self.assertEqual(prop.status, PropertyStatus.SOLD)

        edit_res = self.client.post(
            reverse("accounts:seller_edit_property", kwargs={"pk": prop.pk}),
            {
                "title": "Damak Modern Villa Updated",
                "listing_type": ListingType.SALE,
                "category": PropertyCategory.HOUSES,
                "price": "19500000",
                "pinned_location": "Thana Road, Damak, Koshi Province",
                "address": "Near Thana Road",
                "latitude": "26.671849",
                "longitude": "87.701045",
                "land_area": "10 Kattha",
                "bedrooms": "4",
                "bathrooms": "3",
                "description": "Updated description.",
            },
        )
        self.assertRedirects(edit_res, reverse("accounts:seller_listings"))
        prop.refresh_from_db()
        self.assertEqual(prop.title, "Damak Modern Villa Updated")

        del_res = self.client.post(
            reverse("accounts:seller_delete_property", kwargs={"pk": prop.pk})
        )
        self.assertRedirects(del_res, reverse("accounts:seller_listings"))
        self.assertFalse(Property.objects.filter(pk=prop.pk).exists())
