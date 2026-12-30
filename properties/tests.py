import io
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserRole

from .models import (
    Favorite,
    ListingType,
    Property,
    PropertyCategory,
    PropertyDocument,
    PropertyImage,
    PropertyInquiry,
    PropertyReport,
    PropertyStatus,
    ReportReason,
    ReportStatus,
)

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
        self.assertNotContains(res, "Documents")
        self.assertContains(res, "Review Listing")

    def test_post_creates_property_images_and_updates_seller_dashboard(self):
        self.client.force_login(self.seller)
        img = _make_test_image("front.png")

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
                "images": img,
            },
        )
        self.assertRedirects(res, reverse("accounts:seller_listings"))

        prop = Property.objects.get(owner=self.seller)
        self.assertEqual(prop.title, "Modern 2.5 Storey House in Jhamsikhel")
        self.assertEqual(prop.pinned_location, "Jhamsikhel, Lalitpur, Bagmati Province")
        self.assertEqual(prop.city, "Lalitpur")
        self.assertEqual(prop.status, PropertyStatus.AVAILABLE)
        self.assertEqual(PropertyImage.objects.filter(property=prop, is_primary=True).count(), 1)

        dash_res = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        cards = {c["label"]: c["value"] for c in dash_res.context["summary_cards"]}
        self.assertEqual(cards["Total Property Listings"], 1)
        self.assertEqual(cards["Pending Approval Listings"], 0)
        self.assertEqual(cards["Available Properties"], 1)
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

    def test_upload_up_to_7_photos_at_once_and_reject_8(self):
        self.client.force_login(self.seller)
        base_payload = {
            "title": "Seven Photo Listing",
            "listing_type": ListingType.SALE,
            "category": PropertyCategory.HOUSES,
            "price": "22000000",
            "pinned_location": "Patan, Lalitpur",
            "address": "Near Patan Durbar",
            "latitude": "27.672000",
            "longitude": "85.325000",
            "land_area": "4 Aana",
            "bedrooms": "3",
            "bathrooms": "2",
            "description": "Testing multi-photo upload limit.",
        }

        # 8 photos at once -> rejected
        eight_imgs = [_make_test_image(f"photo_{i}.png") for i in range(8)]
        res_8 = self.client.post(
            reverse("accounts:seller_add_property"),
            {**base_payload, "images": eight_imgs},
        )
        self.assertEqual(res_8.status_code, 200)
        self.assertContains(res_8, "You can upload at most 7 photos at a time")
        self.assertEqual(Property.objects.filter(title="Seven Photo Listing").count(), 0)

        # 7 photos at once -> accepted and persisted
        seven_imgs = [_make_test_image(f"photo_{i}.png") for i in range(7)]
        res_7 = self.client.post(
            reverse("accounts:seller_add_property"),
            {**base_payload, "images": seven_imgs},
        )
        self.assertRedirects(res_7, reverse("accounts:seller_listings"))
        prop = Property.objects.get(title="Seven Photo Listing")
        self.assertEqual(PropertyImage.objects.filter(property=prop).count(), 7)
        self.assertEqual(PropertyImage.objects.filter(property=prop, is_primary=True).count(), 1)

    def test_for_rent_switches_specs_to_apartment_or_house_and_kitchen(self):
        self.client.force_login(self.seller)
        add_url = reverse("accounts:seller_add_property")

        get_res = self.client.get(add_url)
        self.assertContains(get_res, 'id="sale-field-land-area"')
        self.assertContains(get_res, 'id="sale-field-built-up"')
        self.assertContains(get_res, 'id="rent-field-type"')
        self.assertContains(get_res, 'id="rent-field-kitchen"')
        self.assertContains(get_res, "Apartment or House")
        self.assertContains(get_res, "Kitchen")

        # For Rent without Apartment or House -> rejected
        missing_rent_type = self.client.post(
            add_url,
            {
                "title": "Modern 2BHK Rental Unit",
                "listing_type": ListingType.RENT,
                "category": PropertyCategory.APARTMENTS,
                "price": "35000",
                "pinned_location": "Sanepa, Lalitpur",
                "latitude": "27.684500",
                "longitude": "85.304500",
                "kitchens": "1",
                "bedrooms": "2",
                "bathrooms": "2",
                "description": "Bright flat near Sanepa chowk.",
            },
        )
        self.assertEqual(missing_rent_type.status_code, 200)
        self.assertContains(missing_rent_type, "Please select Apartment or House.")

        # For Rent with Apartment + Kitchen (no land_area needed) -> saved cleanly
        ok_rent = self.client.post(
            add_url,
            {
                "title": "Modern 2BHK Rental Unit",
                "listing_type": ListingType.RENT,
                "category": PropertyCategory.APARTMENTS,
                "price": "35000",
                "pinned_location": "Sanepa, Lalitpur",
                "latitude": "27.684500",
                "longitude": "85.304500",
                "rental_property_type": "Apartment",
                "kitchens": "1",
                "bedrooms": "2",
                "bathrooms": "2",
                "description": "Bright flat near Sanepa chowk.",
            },
        )
        self.assertRedirects(ok_rent, reverse("accounts:seller_listings"))
        rent_prop = Property.objects.get(title="Modern 2BHK Rental Unit")
        self.assertEqual(rent_prop.listing_type, ListingType.RENT)
        self.assertEqual(rent_prop.rental_property_type, "Apartment")
        self.assertEqual(rent_prop.land_area, "Apartment")
        self.assertEqual(rent_prop.kitchens, 1)

        detail_res = self.client.get(reverse("properties:detail", kwargs={"pk": rent_prop.pk}))
        self.assertContains(detail_res, "Apartment / House")
        self.assertContains(detail_res, "Kitchen")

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


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class PropertyDiscoveryAndDetailTests(TestCase):
    """Verify public property discovery ORM filtering, sorting, pagination, detail access controls, and actions."""

    def setUp(self):
        self.password = "StrongPass!2026"
        self.seller = User.objects.create_user(
            email="disc_seller@gharjagga.test",
            full_name="Discovery Seller",
            phone_number="9811111111",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )
        self.buyer = User.objects.create_user(
            email="disc_buyer@gharjagga.test",
            full_name="Discovery Buyer",
            phone_number="9822222222",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.admin = User.objects.create_user(
            email="disc_admin@gharjagga.test",
            full_name="Discovery Admin",
            phone_number="9833333333",
            role=UserRole.ADMIN,
            is_staff=True,
            terms_accepted=True,
            password=self.password,
        )

        self.approved_house = Property.objects.create(
            owner=self.seller,
            title="Sunny Jhamsikhel Villa",
            description="Modern bungalow with solar backup and garden.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=35000000,
            land_area="6 Aana",
            area_sqft=2400,
            bedrooms=4,
            bathrooms=3,
            road_access="20 ft Pitched",
            facilities="Parking, Garden, Solar Water",
            city="Lalitpur",
            province="Bagmati Province",
            district="Lalitpur",
            municipality="Lalitpur Metropolitan",
            pinned_location="Jhamsikhel, Lalitpur",
            address="Near British School",
            latitude="27.676100",
            longitude="85.311200",
            status=PropertyStatus.AVAILABLE,
            is_approved=True,
        )
        self.approved_land = Property.objects.create(
            owner=self.seller,
            title="Pokhara Lakeside Plot",
            description="Commercial land near Fewa Lake.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.LAND,
            price=18000000,
            land_area="8 Aana",
            area_sqft=2738,
            bedrooms=0,
            bathrooms=0,
            road_access="16 ft Gravel",
            facilities="Water Supply, Electricity",
            city="Pokhara",
            province="Gandaki Province",
            district="Kaski",
            municipality="Pokhara Metropolitan",
            pinned_location="Lakeside, Pokhara",
            latitude="28.209600",
            longitude="83.959600",
            status=PropertyStatus.AVAILABLE,
            is_approved=True,
        )
        self.unapproved_prop = Property.objects.create(
            owner=self.seller,
            title="Hidden Unapproved Flat",
            description="Should never show publicly.",
            listing_type=ListingType.RENT,
            category=PropertyCategory.FLATS,
            price=25000,
            land_area="1100 sq. ft.",
            city="Kathmandu",
            province="Bagmati Province",
            district="Kathmandu",
            municipality="Kathmandu Metropolitan",
            pinned_location="Baneshwor, Kathmandu",
            latitude="27.691500",
            longitude="85.342000",
            status=PropertyStatus.AVAILABLE,
            is_approved=False,
        )
        self.sold_prop = Property.objects.create(
            owner=self.seller,
            title="Already Sold House",
            description="Already sold listing.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=22000000,
            land_area="4 Aana",
            city="Damak",
            province="Koshi Province",
            district="Jhapa",
            municipality="Damak Municipality",
            pinned_location="Damak, Jhapa",
            latitude="26.671849",
            longitude="87.701045",
            status=PropertyStatus.SOLD,
            is_approved=True,
        )
        self.pending_prop = Property.objects.create(
            owner=self.seller,
            title="Pending Review House",
            description="Pending listing.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=26000000,
            land_area="5 Aana",
            city="Lalitpur",
            province="Bagmati Province",
            district="Lalitpur",
            municipality="Lalitpur Metropolitan",
            pinned_location="Sanepa, Lalitpur",
            latitude="27.684500",
            longitude="85.304500",
            status=PropertyStatus.PENDING,
            is_approved=True,
        )

    def test_public_discovery_shows_only_approved_and_available(self):
        res = self.client.get(reverse("core:buy"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Sunny Jhamsikhel Villa")
        self.assertContains(res, "Pokhara Lakeside Plot")
        self.assertNotContains(res, "Hidden Unapproved Flat")
        self.assertNotContains(res, "Already Sold House")
        self.assertNotContains(res, "Pending Review House")

    def test_orm_filters_combinations_and_preserve_values(self):
        res = self.client.get(
            reverse("core:buy"),
            {
                "q": "solar",
                "category": PropertyCategory.HOUSES,
                "province": "Bagmati",
                "district": "Lalitpur",
                "municipality": "Lalitpur",
                "min_price": "30000000",
                "max_price": "40000000",
                "area": "Aana",
                "road_access": "20 ft",
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Sunny Jhamsikhel Villa")
        self.assertNotContains(res, "Pokhara Lakeside Plot")
        # Filter inputs maintain submitted values and map markers match filtered results
        self.assertContains(res, 'value="solar"')
        self.assertContains(res, 'value="30000000"')
        self.assertContains(res, 'value="Lalitpur"')
        self.assertContains(res, "manage-properties-map")
        self.assertContains(res, "manage-map-data")
        self.assertContains(res, "btn-view-map")
        self.assertContains(res, "btn-fit-markers")
        map_titles = [item["title"] for item in res.context["map_properties"]]
        self.assertEqual(map_titles, ["Sunny Jhamsikhel Villa"])

    def test_invalid_price_range_validation_and_empty_results(self):
        res = self.client.get(
            reverse("core:buy"),
            {"min_price": "50000000", "max_price": "10000000"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Maximum price must be greater than or equal to minimum price.")

        empty_res = self.client.get(reverse("core:buy"), {"q": "NonExistentPlaceXYZ"})
        self.assertEqual(empty_res.status_code, 200)
        self.assertContains(empty_res, "No Properties Match Your Search")

    def test_sorting_options(self):
        asc = self.client.get(reverse("core:buy"), {"sort": "price_asc"})
        self.assertEqual(asc.status_code, 200)
        asc_titles = [p.title for p in asc.context["properties"]]
        self.assertEqual(asc_titles, ["Pokhara Lakeside Plot", "Sunny Jhamsikhel Villa"])

        desc = self.client.get(reverse("core:buy"), {"sort": "price_desc"})
        desc_titles = [p.title for p in desc.context["properties"]]
        self.assertEqual(desc_titles, ["Sunny Jhamsikhel Villa", "Pokhara Lakeside Plot"])

        newest = self.client.get(reverse("core:buy"), {"sort": "newest"})
        newest_titles = [p.title for p in newest.context["properties"]]
        self.assertEqual(newest_titles, ["Pokhara Lakeside Plot", "Sunny Jhamsikhel Villa"])

    def test_pagination_preserves_filter_query(self):
        for idx in range(10):
            Property.objects.create(
                owner=self.seller,
                title=f"Paginated House {idx}",
                description="Paginated listing.",
                listing_type=ListingType.SALE,
                category=PropertyCategory.HOUSES,
                price=10000000 + idx * 100000,
                land_area="4 Aana",
                city="Kathmandu",
                province="Bagmati Province",
                latitude="27.717200",
                longitude="85.324000",
                status=PropertyStatus.AVAILABLE,
                is_approved=True,
            )

        page1 = self.client.get(
            reverse("core:buy"),
            {"category": PropertyCategory.HOUSES, "sort": "price_asc"},
        )
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(page1.context["total_results"], 11)
        self.assertEqual(len(page1.context["properties"]), 9)
        self.assertTrue(page1.context["page_obj"].has_next())
        self.assertIn("category=houses", page1.context["pagination_query"])
        self.assertIn("sort=price_asc", page1.context["pagination_query"])

        page2 = self.client.get(
            reverse("core:buy"),
            {"category": PropertyCategory.HOUSES, "sort": "price_asc", "page": "2"},
        )
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context["properties"]), 2)
        self.assertContains(page2, "Sunny Jhamsikhel Villa")

    def test_detail_page_access_control_and_private_documents_hidden(self):
        PropertyDocument.objects.create(
            property=self.approved_house,
            title="Secret Lalpurja",
            document=SimpleUploadedFile("lalpurja.pdf", b"%PDF-1.4", content_type="application/pdf"),
        )
        # Public user can view approved+available property, without private document exposure
        pub_res = self.client.get(reverse("properties:detail", kwargs={"pk": self.approved_house.pk}))
        self.assertEqual(pub_res.status_code, 200)
        self.assertContains(pub_res, "Sunny Jhamsikhel Villa")
        self.assertContains(pub_res, "Parking")
        self.assertContains(pub_res, "View Seller Details")
        self.assertNotContains(pub_res, "Secret Lalpurja")

        # Anonymous user & unrelated buyer cannot view unapproved/sold/pending properties
        for private_prop in (self.unapproved_prop, self.sold_prop, self.pending_prop):
            self.assertEqual(
                self.client.get(reverse("properties:detail", kwargs={"pk": private_prop.pk})).status_code,
                404,
            )

        self.client.force_login(self.buyer)
        self.assertEqual(
            self.client.get(reverse("properties:detail", kwargs={"pk": self.unapproved_prop.pk})).status_code,
            404,
        )

        # Owner and Admin can still inspect non-public listings
        self.client.force_login(self.seller)
        self.assertEqual(
            self.client.get(reverse("properties:detail", kwargs={"pk": self.unapproved_prop.pk})).status_code,
            200,
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse("properties:detail", kwargs={"pk": self.sold_prop.pk})).status_code,
            200,
        )

    def test_buyer_can_view_seller_public_details_and_active_listings(self):
        seller_url = reverse("accounts:seller_public_profile", kwargs={"pk": self.seller.pk})
        self.client.force_login(self.buyer)

        res = self.client.get(seller_url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, self.seller.full_name)
        self.assertContains(res, self.seller.phone_number)
        self.assertContains(res, self.seller.email)
        self.assertContains(res, "Properties Sold")
        self.assertContains(res, "Properties Rented")
        self.assertContains(res, "Sunny Jhamsikhel Villa")
        self.assertNotContains(res, "Hidden Unapproved Flat")
        self.assertNotContains(res, "Already Sold House")

        # Non-seller account returns 404
        self.assertEqual(
            self.client.get(
                reverse("accounts:seller_public_profile", kwargs={"pk": self.buyer.pk})
            ).status_code,
            404,
        )

    def test_favorite_inquiry_and_report_actions(self):
        detail_url = reverse("properties:detail", kwargs={"pk": self.approved_house.pk})
        fav_url = reverse("properties:toggle_favorite", kwargs={"pk": self.approved_house.pk})
        inq_url = reverse("properties:inquire", kwargs={"pk": self.approved_house.pk})
        rep_url = reverse("properties:report", kwargs={"pk": self.approved_house.pk})

        # Anonymous requests require login
        self.assertEqual(self.client.post(fav_url).status_code, 302)
        self.assertEqual(self.client.post(inq_url, {"message": "Hi"}).status_code, 302)

        self.client.force_login(self.buyer)
        # Toggle favorite on then off
        res1 = self.client.post(fav_url)
        self.assertRedirects(res1, detail_url)
        self.assertTrue(Favorite.objects.filter(user=self.buyer, property=self.approved_house).exists())
        self.client.post(fav_url)
        self.assertFalse(Favorite.objects.filter(user=self.buyer, property=self.approved_house).exists())

        # Submit inquiry
        res_inq = self.client.post(
            inq_url,
            {
                "name": self.buyer.full_name,
                "email": self.buyer.email,
                "phone": "9841000000",
                "message": "Interested in visiting this Friday afternoon.",
            },
        )
        self.assertRedirects(res_inq, detail_url)
        self.assertEqual(PropertyInquiry.objects.filter(property=self.approved_house, sender=self.buyer).count(), 1)

        # Submit report
        res_rep = self.client.post(
            rep_url,
            {
                "reason": ReportReason.MISLEADING,
                "details": "Testing report workflow validation.",
            },
        )
        self.assertRedirects(res_rep, detail_url)
        self.assertEqual(PropertyReport.objects.filter(property=self.approved_house, reporter=self.buyer).count(), 1)

    def test_report_reasons_validation_and_admin_moderation_workflow(self):
        detail_url = reverse("properties:detail", kwargs={"pk": self.approved_house.pk})
        rep_url = reverse("properties:report", kwargs={"pk": self.approved_house.pk})
        land_rep_url = reverse("properties:report", kwargs={"pk": self.approved_land.pk})
        mod_url = reverse("accounts:admin_moderation_queue")

        # Verify all 6 required report reason choices exist
        reason_values = {choice[0] for choice in ReportReason.choices}
        self.assertEqual(
            reason_values,
            {
                "misleading",
                "incorrect_info",
                "duplicate",
                "suspicious",
                "inappropriate",
                "other",
            },
        )

        # Owner cannot report their own listing
        self.client.force_login(self.seller)
        self.client.post(rep_url, {"reason": ReportReason.DUPLICATE, "details": "Self test"})
        self.assertEqual(PropertyReport.objects.count(), 0)

        # Buyer submitting 'Other Concerns' without details is rejected cleanly
        self.client.force_login(self.buyer)
        self.client.post(rep_url, {"reason": ReportReason.OTHER, "details": "   "})
        self.assertEqual(PropertyReport.objects.count(), 0)

        # Buyer submits valid report across reasons and DB stores pending status
        self.client.post(
            rep_url,
            {
                "reason": ReportReason.INCORRECT_INFO,
                "details": "Area says 6 Aana but description specifies less.",
            },
        )
        self.assertEqual(PropertyReport.objects.count(), 1)
        report = PropertyReport.objects.first()
        self.assertEqual(report.status, ReportStatus.PENDING)

        # Duplicate active report from same buyer on same listing is blocked
        self.client.post(rep_url, {"reason": ReportReason.SUSPICIOUS, "details": "Second report"})
        self.assertEqual(PropertyReport.objects.count(), 1)

        # Another listing can be reported with another reason
        self.client.post(
            land_rep_url,
            {"reason": ReportReason.INAPPROPRIATE, "details": "Inappropriate image text."},
        )
        self.assertEqual(PropertyReport.objects.count(), 2)

        # Non-admin cannot access moderation queue or status update endpoint
        update_url = reverse("accounts:admin_report_update", kwargs={"pk": report.pk})
        self.assertEqual(self.client.get(mod_url).status_code, 403)
        self.assertEqual(
            self.client.post(update_url, {"status": ReportStatus.RESOLVED}).status_code,
            403,
        )

        # Admin views queue, filters by status/reason, and updates report status + listing visibility
        self.client.force_login(self.admin)
        queue_res = self.client.get(mod_url)
        self.assertEqual(queue_res.status_code, 200)
        self.assertContains(queue_res, "Sunny Jhamsikhel Villa")
        self.assertContains(queue_res, "Pokhara Lakeside Plot")

        filtered_res = self.client.get(mod_url, {"reason": ReportReason.INAPPROPRIATE})
        self.assertContains(filtered_res, "Pokhara Lakeside Plot")
        self.assertNotContains(filtered_res, "Sunny Jhamsikhel Villa")

        update_res = self.client.post(
            update_url,
            {
                "status": ReportStatus.RESOLVED,
                "listing_action": "hide",
                "admin_notes": "Verified area mismatch; listing hidden pending seller correction.",
            },
        )
        self.assertRedirects(update_res, mod_url)
        report.refresh_from_db()
        self.approved_house.refresh_from_db()
        self.assertEqual(report.status, ReportStatus.RESOLVED)
        self.assertEqual(report.reviewed_by, self.admin)
        self.assertIsNotNone(report.reviewed_at)
        self.assertFalse(self.approved_house.is_approved)
        self.assertFalse(self.approved_house.is_public)

        # Now hidden listing no longer appears on public discovery
        buy_res = self.client.get(reverse("core:buy"))
        self.assertNotContains(buy_res, "Sunny Jhamsikhel Villa")

        # Buyer sees their submitted reports in 'My Reports' inside Recent Activity with updated status & notes
        self.client.force_login(self.buyer)
        buyer_act_res = self.client.get(reverse("accounts:buyer_activity"))
        self.assertEqual(buyer_act_res.status_code, 200)
        self.assertContains(buyer_act_res, 'id="my-reports"')
        self.assertContains(buyer_act_res, "My Reports")
        self.assertContains(buyer_act_res, "Sunny Jhamsikhel Villa")
        self.assertContains(buyer_act_res, "Incorrect Property Information")
        self.assertContains(buyer_act_res, "Resolved")
        self.assertContains(buyer_act_res, "Verified area mismatch; listing hidden pending seller correction.")
        self.assertContains(buyer_act_res, "Listing Unavailable")
        self.assertContains(buyer_act_res, "Pokhara Lakeside Plot")
        self.assertContains(buyer_act_res, "Pending Review")

        # Detail page links back to My Reports and offers Delete Report while an open report exists
        land_detail = self.client.get(reverse("properties:detail", kwargs={"pk": self.approved_land.pk}))
        self.assertContains(land_detail, "View My Reports")
        self.assertContains(land_detail, "Delete Report")
        self.assertContains(buyer_act_res, 'class="activity-split-grid"')
        self.assertContains(buyer_act_res, "Delete Report")

        # Seller and Admin Recent Activity pages also use horizontal split grid and My Reports
        self.client.force_login(self.seller)
        seller_act_res = self.client.get(reverse("accounts:seller_activity"))
        self.assertContains(seller_act_res, 'class="activity-split-grid"')
        self.assertContains(seller_act_res, 'id="my-reports"')
        self.assertContains(seller_act_res, "You have not reported any property listings yet.")

        # Non-reporter cannot delete the buyer's report
        land_report = PropertyReport.objects.get(property=self.approved_land, reporter=self.buyer)
        del_url = reverse("properties:delete_my_report", kwargs={"pk": land_report.pk})
        self.assertEqual(self.client.post(del_url).status_code, 404)

        # Reporter can delete their own report and redirect cleanly to #my-reports
        self.client.force_login(self.buyer)
        del_res = self.client.post(del_url)
        self.assertRedirects(del_res, f"{reverse('accounts:buyer_activity')}#my-reports")
        self.assertFalse(PropertyReport.objects.filter(pk=land_report.pk).exists())

        self.client.force_login(self.admin)
        admin_act_res = self.client.get(reverse("accounts:admin_activity"))
        self.assertContains(admin_act_res, 'class="activity-split-grid"')
        self.assertContains(admin_act_res, 'id="my-reports"')
