import tempfile
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    Notification,
    NotificationCategory,
    NotificationLevel,
    SellerVerificationRequest,
    SellerVerificationStatus,
    UserRole,
)

User = get_user_model()


class AuthenticationAndRoleTests(TestCase):
    """Test registration, login, logout, profile management, and role restrictions."""

    def setUp(self):
        self.password = "StrongPass!2026"
        self.buyer = User.objects.create_user(
            email="buyer@gharjagga.test",
            username="buyer_user",
            full_name="Bikash Buyer",
            phone_number="+9779800000001",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.seller = User.objects.create_user(
            email="seller@gharjagga.test",
            username="seller_user",
            full_name="Sita Seller",
            phone_number="+9779800000002",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )
        self.agent = User.objects.create_user(
            email="agent@gharjagga.test",
            username="agent_user",
            full_name="Anil Agent",
            phone_number="+9779800000003",
            role=UserRole.AGENT,
            terms_accepted=True,
            password=self.password,
        )
        self.admin = User.objects.create_superuser(
            email="admin@gharjagga.test",
            username="admin_user",
            password=self.password,
        )

    def test_register_buyer_and_redirect_to_buyer_dashboard(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Nabin Rai",
                "email": "Nabin@Example.com",
                "phone_number": "+977 9841234567",
                "role": UserRole.BUYER,
                "password1": "SecurePass!99",
                "password2": "SecurePass!99",
                "terms_accepted": "on",
            },
        )
        self.assertRedirects(response, reverse("accounts:buyer_dashboard"))
        user = User.objects.get(email="nabin@example.com")
        self.assertEqual(user.role, UserRole.BUYER)
        self.assertTrue(user.terms_accepted)
        self.assertTrue(user.check_password("SecurePass!99"))

    def test_cannot_register_as_admin(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "Attacker",
                "email": "attacker@example.com",
                "phone_number": "9801112223",
                "role": UserRole.ADMIN,
                "password1": "SecurePass!99",
                "password2": "SecurePass!99",
                "terms_accepted": "on",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="attacker@example.com").exists())

    def test_register_requires_terms_acceptance(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "full_name": "No Terms User",
                "email": "noterms@example.com",
                "phone_number": "9801112224",
                "role": UserRole.SELLER,
                "password1": "SecurePass!99",
                "password2": "SecurePass!99",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(email="noterms@example.com").exists())

    def test_login_by_email_and_username_and_remember_me(self):
        # Login by email without remember_me -> browser-session expiry (0)
        res_email = self.client.post(
            reverse("accounts:login"),
            {"identifier": "SELLER@gharjagga.test", "password": self.password},
        )
        self.assertRedirects(res_email, reverse("accounts:seller_dashboard"))
        self.assertEqual(self.client.session.get_expiry_age(), settings.SESSION_COOKIE_AGE if not self.client.session.get_expire_at_browser_close() else settings.SESSION_COOKIE_AGE)
        self.assertTrue(self.client.session.get_expire_at_browser_close())

        # Logout via POST
        res_logout = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(res_logout, reverse("core:home"))

        # Login by username with remember_me=True
        res_user = self.client.post(
            reverse("accounts:login"),
            {"identifier": "agent_user", "password": self.password, "remember_me": "on"},
        )
        self.assertRedirects(res_user, reverse("accounts:agent_dashboard"))
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_invalid_login_shows_error(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"identifier": "buyer@gharjagga.test", "password": "WrongPassword123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid email/username or password")

    def test_logout_requires_post(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 405)

    def test_anonymous_user_redirected_from_protected_pages(self):
        protected_urls = [
            reverse("accounts:dashboard"),
            reverse("accounts:buyer_dashboard"),
            reverse("accounts:seller_dashboard"),
            reverse("accounts:agent_dashboard"),
            reverse("accounts:admin_dashboard"),
            reverse("accounts:profile"),
            reverse("accounts:edit_profile"),
            reverse("accounts:change_password"),
        ]
        for url in protected_urls:
            res = self.client.get(url)
            self.assertEqual(res.status_code, 302, f"Expected redirect for {url}")
            self.assertIn(reverse("accounts:login"), res["Location"])

    def test_role_restrictions_enforce_403_server_side(self):
        # Buyer cannot access Seller, Agent, or Admin dashboards
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("accounts:buyer_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:seller_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:agent_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:admin_dashboard")).status_code, 403)

        # Seller cannot access Buyer, Agent, or Admin dashboards
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("accounts:seller_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:buyer_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:agent_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:admin_dashboard")).status_code, 403)

        # Agent cannot access Buyer, Seller, or Admin dashboards
        self.client.force_login(self.agent)
        self.assertEqual(self.client.get(reverse("accounts:agent_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:buyer_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:seller_dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:admin_dashboard")).status_code, 403)

        # Admin can access Admin dashboard
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:admin_dashboard")).status_code, 200)

    def test_edit_profile_cannot_escalate_role(self):
        self.client.force_login(self.buyer)
        response = self.client.post(
            reverse("accounts:edit_profile"),
            {
                "full_name": "Bikash Updated",
                "email": "buyer@gharjagga.test",
                "phone_number": "+9779811111111",
                "role": UserRole.ADMIN,
            },
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.buyer.refresh_from_db()
        self.assertEqual(self.buyer.full_name, "Bikash Updated")
        self.assertEqual(self.buyer.role, UserRole.BUYER)

    def test_change_password_updates_hash_and_preserves_session(self):
        self.client.force_login(self.buyer)
        response = self.client.post(
            reverse("accounts:change_password"),
            {
                "old_password": self.password,
                "new_password1": "NewStrongPass!2027",
                "new_password2": "NewStrongPass!2027",
            },
        )
        self.assertRedirects(response, reverse("accounts:profile"))
        self.buyer.refresh_from_db()
        self.assertTrue(self.buyer.check_password("NewStrongPass!2027"))
        # Session should remain authenticated
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

    def test_seller_profile_shows_realtime_sold_and_rented_counts_in_separate_column(self):
        from properties.models import ListingType, Property, PropertyCategory, PropertyStatus

        stats_url = reverse("accounts:seller_profile_stats")
        profile_url = reverse("accounts:profile")

        # Non-seller does not see seller stats column or API
        self.client.force_login(self.buyer)
        buyer_profile = self.client.get(profile_url)
        self.assertNotContains(buyer_profile, 'id="seller-profile-stats"')
        self.assertEqual(self.client.get(stats_url).status_code, 403)

        # Create real sale + rent properties for seller
        Property.objects.create(
            owner=self.seller,
            title="Sold House",
            description="Sold.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=20000000,
            land_area="4 Aana",
            city="Lalitpur",
            latitude="27.670000",
            longitude="85.320000",
            status=PropertyStatus.SOLD,
        )
        Property.objects.create(
            owner=self.seller,
            title="Rented Flat",
            description="Rented out.",
            listing_type=ListingType.RENT,
            category=PropertyCategory.FLATS,
            price=30000,
            land_area="1100 sq. ft.",
            city="Kathmandu",
            latitude="27.710000",
            longitude="85.330000",
            status=PropertyStatus.SOLD,
        )
        Property.objects.create(
            owner=self.seller,
            title="Available Land",
            description="Still available.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.LAND,
            price=15000000,
            land_area="5 Aana",
            city="Bhaktapur",
            latitude="27.671000",
            longitude="85.429000",
            status=PropertyStatus.AVAILABLE,
        )

        self.client.force_login(self.seller)
        seller_profile = self.client.get(profile_url)
        self.assertEqual(seller_profile.status_code, 200)
        self.assertContains(seller_profile, "has-seller-stats")
        self.assertContains(seller_profile, 'id="seller-profile-stats"')
        self.assertContains(seller_profile, "Properties Sold")
        self.assertContains(seller_profile, "Properties Rented")
        self.assertEqual(
            seller_profile.context["seller_stats"],
            {"sold_count": 1, "rented_count": 1, "available_count": 1, "total_count": 3},
        )

        api_res = self.client.get(stats_url)
        self.assertEqual(api_res.status_code, 200)
        self.assertEqual(
            api_res.json(),
            {"sold_count": 1, "rented_count": 1, "available_count": 1, "total_count": 3},
        )

    def test_dashboards_render_sidebar_header_summary_and_recent_activity(self):
        dashboard_cases = [
            (self.buyer, "accounts:buyer_dashboard", "Buyer Workspace", "Saved Properties"),
            (self.seller, "accounts:seller_dashboard", "Seller Workspace", "Inquiries Received"),
            (self.agent, "accounts:agent_dashboard", "Agent Workspace", "Recent Activity"),
            (self.admin, "accounts:admin_dashboard", "Administration", "Role Distribution"),
        ]
        for user, url_name, expected_eyebrow, expected_section in dashboard_cases:
            self.client.force_login(user)
            res = self.client.get(reverse(url_name))
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, 'class="role-nav"')
            self.assertContains(res, "dash-header")
            self.assertContains(res, expected_section)
            self.assertContains(res, expected_eyebrow)
            self.assertNotContains(res, 'class="main-nav"')

    def test_admin_dashboard_reflects_real_database_counts(self):
        self.client.force_login(self.admin)
        res = self.client.get(reverse("accounts:admin_dashboard"))
        self.assertEqual(res.status_code, 200)
        cards = {c["label"]: c["value"] for c in res.context["summary_cards"]}
        self.assertEqual(cards["Total Users"], 4)
        self.assertEqual(cards["Buyers & Sellers"], 2)
        self.assertEqual(cards["Registered Agents"], 1)
        self.assertEqual(cards["Pending Agent Verifications"], 1)

        # Verify another agent and confirm DB count updates dynamically
        User.objects.create_user(
            email="verified_agent@gharjagga.test",
            full_name="Verified Agent",
            phone_number="+9779800000099",
            role=UserRole.AGENT,
            is_verified=True,
            terms_accepted=True,
            password=self.password,
        )
        res_after = self.client.get(reverse("accounts:admin_dashboard"))
        cards_after = {c["label"]: c["value"] for c in res_after.context["summary_cards"]}
        self.assertEqual(cards_after["Total Users"], 5)
        self.assertEqual(cards_after["Registered Agents"], 2)
        self.assertEqual(cards_after["Pending Agent Verifications"], 1)

    def test_agent_dashboard_reflects_verification_and_scoped_listings(self):
        self.client.force_login(self.agent)
        res = self.client.get(reverse("accounts:agent_dashboard"))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "agent-showcase.jpg")
        self.assertContains(res, 'id="my-reports"')
        cards = {c["label"]: c["value"] for c in res.context["summary_cards"]}
        self.assertEqual(cards["Authorized Listings"], 0)
        self.assertEqual(cards["Verified Agents"], 0)
        self.assertEqual(cards["Agent Verification"], "Pending")

        self.agent.is_verified = True
        self.agent.save()
        res_verified = self.client.get(reverse("accounts:agent_dashboard"))
        cards_verified = {c["label"]: c["value"] for c in res_verified.context["summary_cards"]}
        self.assertEqual(cards_verified["Verified Agents"], 1)
        self.assertEqual(cards_verified["Agent Verification"], "Verified")

    def test_unimplemented_feature_links_enforce_roles_and_raise_not_implemented(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("accounts:admin_moderation_queue")).status_code, 403)
        with self.assertRaises(NotImplementedError):
            self.client.get(reverse("accounts:buyer_favorites"))

        self.client.force_login(self.admin)
        mod_res = self.client.get(reverse("accounts:admin_moderation_queue"))
        self.assertEqual(mod_res.status_code, 200)
        self.assertContains(mod_res, "Reported Listings Queue")
        with self.assertRaises(NotImplementedError):
            self.client.get(reverse("accounts:admin_agent_verification"))

    def test_admin_recent_activity_moved_to_dedicated_page(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("accounts:admin_activity")).status_code, 403)

        self.client.force_login(self.admin)
        overview_res = self.client.get(reverse("accounts:admin_dashboard"))
        self.assertEqual(overview_res.status_code, 200)
        self.assertNotContains(overview_res, 'id="recent-activity-heading"')

        activity_res = self.client.get(reverse("accounts:admin_activity"))
        self.assertEqual(activity_res.status_code, 200)
        self.assertContains(activity_res, 'id="recent-activity-heading"')
        self.assertContains(activity_res, "registered")

    def test_admin_registered_users_page_view_more_and_user_details(self):
        users_url = reverse("accounts:admin_users")
        detail_url = reverse("accounts:admin_user_detail", kwargs={"pk": self.seller.pk})

        # Non-admins cannot view the registered users directory or user details
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(users_url).status_code, 403)
        self.assertEqual(self.client.get(detail_url).status_code, 403)

        # Admin Overview shows View More linking to dedicated users page + View Details
        self.client.force_login(self.admin)
        overview_res = self.client.get(reverse("accounts:admin_dashboard"))
        self.assertEqual(overview_res.status_code, 200)
        self.assertContains(overview_res, "View More")
        self.assertContains(overview_res, users_url)
        self.assertContains(overview_res, detail_url)
        self.assertNotContains(overview_res, ">Live DB<")

        # Dedicated Registered Users page lists and filters accounts
        users_res = self.client.get(users_url)
        self.assertEqual(users_res.status_code, 200)
        self.assertContains(users_res, self.seller.email)
        self.assertContains(users_res, self.buyer.email)
        self.assertContains(users_res, detail_url)

        filtered_res = self.client.get(users_url, {"role": UserRole.SELLER, "q": self.seller.email})
        self.assertEqual(filtered_res.status_code, 200)
        self.assertContains(filtered_res, self.seller.email)
        self.assertNotContains(filtered_res, self.buyer.email)

        # Full user detail page renders complete account metadata and DB footprint
        detail_res = self.client.get(detail_url)
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, "Full Account Record")
        self.assertContains(detail_res, self.seller.full_name)
        self.assertContains(detail_res, self.seller.email)
        self.assertContains(detail_res, self.seller.phone_number)
        self.assertContains(detail_res, f"@{self.seller.username}")
        self.assertContains(detail_res, "Platform Footprint")

    def test_admin_soft_ban_suspend_stops_login_and_shows_proper_message(self):
        suspend_url = reverse("accounts:admin_user_suspend", kwargs={"pk": self.seller.pk})
        unsuspend_url = reverse("accounts:admin_user_unsuspend", kwargs={"pk": self.seller.pk})
        detail_url = reverse("accounts:admin_user_detail", kwargs={"pk": self.seller.pk})
        login_url = reverse("accounts:login")

        future_dt = timezone.localtime(timezone.now() + timedelta(days=5))
        past_dt = timezone.localtime(timezone.now() - timedelta(days=1))

        # Non-admin receives 403 when attempting to suspend/unsuspend
        self.client.force_login(self.buyer)
        self.assertEqual(
            self.client.post(
                suspend_url,
                {
                    "suspended_until": future_dt.strftime("%Y-%m-%dT%H:%M"),
                    "suspension_reason": "Unauthorized",
                    "suspension_improvements": "Unauthorized",
                },
            ).status_code,
            403,
        )

        # Admin cannot suspend an admin account
        self.client.force_login(self.admin)
        admin_self_suspend = self.client.post(
            reverse("accounts:admin_user_suspend", kwargs={"pk": self.admin.pk}),
            {
                "suspended_until": future_dt.strftime("%Y-%m-%dT%H:%M"),
                "suspension_reason": "Self test",
                "suspension_improvements": "Self test",
            },
        )
        self.assertRedirects(
            admin_self_suspend,
            reverse("accounts:admin_user_detail", kwargs={"pk": self.admin.pk}),
        )
        self.admin.refresh_from_db()
        self.assertFalse(self.admin.is_suspended)

        # Past till date is rejected
        bad_res = self.client.post(
            suspend_url,
            {
                "suspended_until": past_dt.strftime("%Y-%m-%dT%H:%M"),
                "suspension_reason": "Fake pricing submitted repeatedly.",
                "suspension_improvements": "Verify real market pricing before posting.",
            },
        )
        self.assertEqual(bad_res.status_code, 200)
        self.assertContains(bad_res, "Suspension till date must be in the future.")
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_suspended)

        # Valid soft ban succeeds and updates Registered Users & Detail view
        ok_res = self.client.post(
            suspend_url,
            {
                "suspended_until": future_dt.strftime("%Y-%m-%dT%H:%M"),
                "suspension_reason": "Repeated duplicate and misleading property prices.",
                "suspension_improvements": "Remove duplicate ads and submit accurate Lalpurja details.",
            },
        )
        self.assertRedirects(ok_res, detail_url)
        self.seller.refresh_from_db()
        self.assertTrue(self.seller.is_suspended)
        self.assertTrue(self.seller.is_currently_suspended)

        susp_list = self.client.get(reverse("accounts:admin_users"), {"status": "suspended"})
        self.assertContains(susp_list, self.seller.email)

        # Logout admin; Seller attempts login with wrong password -> normal invalid error
        self.client.logout()
        wrong_login = self.client.post(
            login_url,
            {"identifier": self.seller.email, "password": "WrongPassword!"},
        )
        self.assertEqual(wrong_login.status_code, 200)
        self.assertNotContains(wrong_login, "Repeated duplicate and misleading property prices.")

        # Seller attempts login with correct password -> stopped + proper suspension message displayed
        blocked_login = self.client.post(
            login_url,
            {"identifier": self.seller.email, "password": self.password},
        )
        self.assertEqual(blocked_login.status_code, 200)
        self.assertFalse(blocked_login.wsgi_request.user.is_authenticated)
        self.assertContains(blocked_login, "Account Temporarily Suspended")
        self.assertContains(blocked_login, "Repeated duplicate and misleading property prices.")
        self.assertContains(blocked_login, "Remove duplicate ads and submit accurate Lalpurja details.")
        self.assertContains(blocked_login, "Suspended Till Date:")

        # Admin lifts suspension -> Seller can sign in again
        self.client.force_login(self.admin)
        lift_res = self.client.post(unsuspend_url)
        self.assertRedirects(lift_res, detail_url)
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_suspended)

        self.client.logout()
        allowed_login = self.client.post(
            login_url,
            {"identifier": self.seller.email, "password": self.password},
        )
        self.assertRedirects(allowed_login, reverse("accounts:seller_dashboard"))

        # Active logged-in session is immediately logged out if admin suspends user
        self.assertEqual(self.client.get(reverse("accounts:seller_dashboard")).status_code, 200)
        self.seller.suspend_account(
            admin_user=self.admin,
            until_dt=timezone.now() + timedelta(days=2),
            reason="Violated listing rules mid-session.",
            improvements="Correct your listing description and pricing.",
        )
        kicked_res = self.client.get(reverse("accounts:seller_dashboard"), follow=True)
        self.assertRedirects(kicked_res, login_url)
        self.assertFalse(kicked_res.wsgi_request.user.is_authenticated)
        self.assertContains(kicked_res, "Violated listing rules mid-session.")
        self.assertContains(kicked_res, "Correct your listing description and pricing.")

    def test_seller_recent_activity_in_profile_dropdown_and_dedicated_page(self):
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("accounts:seller_activity")).status_code, 403)

        self.client.force_login(self.seller)
        overview_res = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(overview_res.status_code, 200)
        self.assertContains(overview_res, reverse("accounts:seller_activity"))
        self.assertNotContains(overview_res, 'id="recent-activity-heading"')

        activity_res = self.client.get(reverse("accounts:seller_activity"))
        self.assertEqual(activity_res.status_code, 200)
        self.assertContains(activity_res, 'id="recent-activity-heading"')
        self.assertContains(activity_res, "Account Created")

    def test_buyer_recent_activity_in_profile_dropdown_and_dedicated_page(self):
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("accounts:buyer_activity")).status_code, 403)

        self.client.force_login(self.buyer)
        overview_res = self.client.get(reverse("accounts:buyer_dashboard"))
        self.assertEqual(overview_res.status_code, 200)
        self.assertContains(overview_res, reverse("accounts:buyer_activity"))
        self.assertNotContains(overview_res, 'id="recent-activity-heading"')

        activity_res = self.client.get(reverse("accounts:buyer_activity"))
        self.assertEqual(activity_res.status_code, 200)
        self.assertContains(activity_res, 'id="recent-activity-heading"')
        self.assertContains(activity_res, "Account Created")

    def test_seller_dashboard_covers_all_required_sections_and_routes(self):
        self.client.force_login(self.buyer)
        for url_name in (
            "accounts:seller_add_property",
            "accounts:seller_listings",
            "accounts:seller_inquiries",
            "accounts:seller_messages",
        ):
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 403)

        self.client.force_login(self.seller)
        res = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(res.status_code, 200)
        cards = {c["label"]: c["value"] for c in res.context["summary_cards"]}
        self.assertEqual(cards["Total Property Listings"], 0)
        self.assertEqual(cards["Available Properties"], 0)
        self.assertEqual(cards["Sold Properties"], 0)
        self.assertEqual(cards["Pending Approval Listings"], 0)
        self.assertEqual(res.context["inquiries_received_count"], 0)
        self.assertEqual(res.context["messages_count"], 0)

        for expected in (
            "Total Property Listings",
            "Available Properties",
            "Sold Properties",
            "Pending Approval Listings",
            "Add New Property",
            "Manage My Properties",
            "Inquiries Received",
            "Messages",
            "Profile Settings",
        ):
            self.assertContains(res, expected)
        self.assertNotContains(res, "Uploaded Documents")

        self.assertEqual(self.client.get(reverse("accounts:seller_add_property")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:seller_listings")).status_code, 200)
        self.assertRedirects(
            self.client.get(reverse("accounts:seller_messages")),
            reverse("messaging:inbox"),
        )

        with self.assertRaises(NotImplementedError):
            self.client.get(reverse("accounts:seller_inquiries"))


class SellerProfileVerificationTests(TestCase):
    """End-to-end tests for Seller Profile Verification System (Seller + Admin + RBAC)."""

    def setUp(self):
        self._temp_media = tempfile.TemporaryDirectory()
        self._override = override_settings(MEDIA_ROOT=self._temp_media.name)
        self._override.enable()

        self.password = "StrongPass!2026"
        self.seller = User.objects.create_user(
            email="verify_seller@gharjagga.test",
            username="verify_seller",
            full_name="Sita Gurung",
            phone_number="+9779811111111",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )
        self.other_seller = User.objects.create_user(
            email="other_seller@gharjagga.test",
            username="other_seller",
            full_name="Hari Adhikari",
            phone_number="+9779811111112",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )
        self.buyer = User.objects.create_user(
            email="verify_buyer@gharjagga.test",
            username="verify_buyer",
            full_name="Bikash Thapa",
            phone_number="+9779811111113",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.admin = User.objects.create_user(
            email="verify_admin@gharjagga.test",
            username="verify_admin",
            full_name="Deep Admin",
            phone_number="+9779811111114",
            role=UserRole.ADMIN,
            terms_accepted=True,
            password=self.password,
        )

    def tearDown(self):
        self._override.disable()
        self._temp_media.cleanup()

    def _sample_file(self, name="citizenship.pdf", content=b"%PDF-1.4 test doc"):
        return SimpleUploadedFile(name, content, content_type="application/pdf")

    def _submit_verification(self, legal_name="Sita Gurung", dob="1995-05-15", notes="Citizenship front/back attached for verification."):
        return self.client.post(
            reverse("accounts:seller_verify_profile"),
            {
                "full_legal_name": legal_name,
                "date_of_birth": dob,
                "id_document": self._sample_file("national_id.pdf"),
                "professional_certifications": self._sample_file("license_cert.png", b"\x89PNG\r\n\x1a\nfake"),
                "experience_certificates": self._sample_file("experience.pdf"),
                "verification_notes": notes,
            },
            follow=True,
        )

    def test_role_access_controls_and_dropdown_link(self):
        # Anonymous redirected to login
        res_anon = self.client.get(reverse("accounts:seller_verify_profile"))
        self.assertEqual(res_anon.status_code, 302)

        # Buyer blocked from seller verification & admin verification queue
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("accounts:seller_verify_profile")).status_code, 403)
        self.assertEqual(self.client.get(reverse("accounts:admin_verification_requests")).status_code, 403)
        buyer_dash = self.client.get(reverse("accounts:buyer_dashboard"))
        self.assertNotContains(buyer_dash, reverse("accounts:seller_verify_profile"))

        # Seller blocked from admin verification queue, but sees Verify Profile in dropdown
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(reverse("accounts:admin_verification_requests")).status_code, 403)
        seller_dash = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(seller_dash.status_code, 200)
        self.assertContains(seller_dash, reverse("accounts:seller_verify_profile"))
        self.assertContains(seller_dash, "Verify Profile")

        # Profile default status is Not Verified
        profile_res = self.client.get(reverse("accounts:profile"))
        self.assertContains(profile_res, "Not Verified")

        # Admin blocked from seller submission form, sees Verification Requests on Admin Dashboard
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("accounts:seller_verify_profile")).status_code, 403)
        admin_dash = self.client.get(reverse("accounts:admin_dashboard"))
        self.assertEqual(admin_dash.status_code, 200)
        self.assertContains(admin_dash, reverse("accounts:admin_verification_requests"))
        self.assertContains(admin_dash, "Verification Requests")

    def test_seller_form_validation_and_duplicate_pending_block(self):
        self.client.force_login(self.seller)

        # Legal name mismatch must be rejected
        bad_name_res = self._submit_verification(legal_name="Wrong Person Name")
        self.assertEqual(bad_name_res.status_code, 200)
        self.assertEqual(SellerVerificationRequest.objects.count(), 0)
        self.assertContains(bad_name_res, "must match your Gharjagga profile name")

        # Missing compulsory ID document & short notes
        bad_missing_res = self.client.post(
            reverse("accounts:seller_verify_profile"),
            {
                "full_legal_name": "Sita Gurung",
                "date_of_birth": "1995-05-15",
                "verification_notes": "short",
            },
        )
        self.assertEqual(bad_missing_res.status_code, 200)
        self.assertEqual(SellerVerificationRequest.objects.count(), 0)

        # Valid submission succeeds and transitions status to Pending
        ok_res = self._submit_verification(legal_name="sita  gurung")
        self.assertEqual(ok_res.status_code, 200)
        self.assertEqual(SellerVerificationRequest.objects.count(), 1)
        req = SellerVerificationRequest.objects.get()
        self.assertEqual(req.status, SellerVerificationStatus.PENDING)
        self.assertEqual(req.attempt_number, 1)
        self.assertEqual(self.seller.seller_verification_status, "pending")
        self.assertContains(ok_res, "Pending")

        # Pending request does not consume failed attempts
        summary = self.seller.get_seller_verification_summary()
        self.assertEqual(summary["attempts_used"], 0)
        self.assertEqual(summary["remaining_attempts"], 3)
        self.assertFalse(summary["can_submit"])

        # Duplicate POST while pending is blocked
        dup_res = self._submit_verification()
        self.assertEqual(dup_res.status_code, 200)
        self.assertEqual(SellerVerificationRequest.objects.count(), 1)
        self.assertContains(dup_res, "pending admin review")

        # Document access control: owning seller & admin allowed, buyer/other seller receive 403
        doc_url = reverse("accounts:verification_document", args=[req.pk, "id_document"])
        res_owner_doc = self.client.get(doc_url)
        self.assertEqual(res_owner_doc.status_code, 200)
        res_owner_doc.close()

        self.client.force_login(self.other_seller)
        self.assertEqual(self.client.get(doc_url).status_code, 403)

        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(doc_url).status_code, 403)

        self.client.force_login(self.admin)
        res_admin_doc = self.client.get(doc_url)
        self.assertEqual(res_admin_doc.status_code, 200)
        res_admin_doc.close()

    def test_three_rejections_lock_verification_permanently(self):
        for attempt in range(1, 4):
            self.client.force_login(self.seller)
            res = self._submit_verification(notes=f"Submission attempt {attempt} with clear citizenship scan.")
            self.assertEqual(res.status_code, 200)

            latest_req = SellerVerificationRequest.objects.filter(seller=self.seller).latest("created_at")
            self.assertEqual(latest_req.attempt_number, attempt)

            # Admin views queue and tries rejecting without reason first
            self.client.force_login(self.admin)
            queue_res = self.client.get(reverse("accounts:admin_verification_requests"))
            self.assertContains(queue_res, "Sita Gurung")
            if attempt > 1:
                self.assertContains(queue_res, f"Attempt #{attempt - 1}")

            missing_reason_res = self.client.post(
                reverse("accounts:admin_verification_review", args=[latest_req.pk]),
                {"decision": "reject", "rejection_reason": ""},
                follow=True,
            )
            latest_req.refresh_from_db()
            self.assertEqual(latest_req.status, SellerVerificationStatus.PENDING)
            self.assertContains(missing_reason_res, "compulsory")

            # Admin rejects with valid reason
            reject_res = self.client.post(
                reverse("accounts:admin_verification_review", args=[latest_req.pk]),
                {"decision": "reject", "rejection_reason": f"Blurry ID document on attempt {attempt}."},
                follow=True,
            )
            self.assertEqual(reject_res.status_code, 200)
            latest_req.refresh_from_db()
            self.assertEqual(latest_req.status, SellerVerificationStatus.REJECTED)
            self.seller.refresh_from_db()
            self.assertFalse(self.seller.is_verified)
            self.assertEqual(self.seller.seller_verification_status, "not_verified")

        # After 3 rejections, verification must be permanently disabled
        self.client.force_login(self.seller)
        locked_page = self.client.get(reverse("accounts:seller_verify_profile"))
        self.assertContains(locked_page, "permanently")
        self.assertContains(locked_page, "Not Verified")
        self.assertNotContains(locked_page, 'id="seller-verification-form"')

        blocked_post = self._submit_verification(notes="Attempt 4 should never work")
        self.assertEqual(SellerVerificationRequest.objects.filter(seller=self.seller).count(), 3)
        self.assertContains(blocked_post, "permanently disabled")

    def test_admin_approval_sets_verified_status_and_badge(self):
        self.client.force_login(self.other_seller)
        sub_res = self.client.post(
            reverse("accounts:seller_verify_profile"),
            {
                "full_legal_name": "Hari Adhikari",
                "date_of_birth": "1992-08-20",
                "id_document": self._sample_file("hari_id.pdf"),
                "verification_notes": "Citizenship and land deed ownership verification notes.",
            },
            follow=True,
        )
        self.assertEqual(sub_res.status_code, 200)
        ver_req = SellerVerificationRequest.objects.get(seller=self.other_seller)

        self.client.force_login(self.admin)
        approve_res = self.client.post(
            reverse("accounts:admin_verification_review", args=[ver_req.pk]),
            {"decision": "approve"},
            follow=True,
        )
        self.assertEqual(approve_res.status_code, 200)

        ver_req.refresh_from_db()
        self.other_seller.refresh_from_db()
        self.assertEqual(ver_req.status, SellerVerificationStatus.APPROVED)
        self.assertEqual(ver_req.reviewed_by, self.admin)
        self.assertTrue(self.other_seller.is_verified)
        self.assertEqual(self.other_seller.seller_verification_status, "verified")

        # Seller profile and public profile show Verified badge
        self.client.force_login(self.other_seller)
        profile_res = self.client.get(reverse("accounts:profile"))
        self.assertContains(profile_res, "Verified")

        self.client.force_login(self.buyer)
        pub_res = self.client.get(reverse("accounts:seller_public_profile", args=[self.other_seller.pk]))
        self.assertEqual(pub_res.status_code, 200)
        self.assertContains(pub_res, "Verified Seller")

    def test_document_image_preview_rendering_on_seller_and_admin(self):
        self.client.force_login(self.seller)
        form_page = self.client.get(reverse("accounts:seller_verify_profile"))
        self.assertContains(form_page, 'id="preview-id_document"')
        self.assertContains(form_page, 'id="doc-preview-modal"')

        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00"
            b"\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        res = self.client.post(
            reverse("accounts:seller_verify_profile"),
            {
                "full_legal_name": "Sita Gurung",
                "date_of_birth": "1995-05-15",
                "id_document": SimpleUploadedFile("national_id_front.png", png_bytes, content_type="image/png"),
                "verification_notes": "Uploaded crisp PNG image of National ID card.",
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        ver_req = SellerVerificationRequest.objects.get(seller=self.seller)
        self.assertTrue(ver_req.id_document_is_image)

        doc_url = reverse("accounts:verification_document", args=[ver_req.pk, "id_document"])
        self.assertContains(res, f'<img\n                                                    src="{doc_url}"', html=False)
        self.assertContains(res, "Preview Image")

        doc_res = self.client.get(doc_url)
        self.assertEqual(doc_res.status_code, 200)
        self.assertEqual(doc_res["Content-Type"], "image/png")
        self.assertTrue(doc_res["Content-Disposition"].startswith("inline;"))
        doc_res.close()

        self.client.force_login(self.admin)
        admin_res = self.client.get(reverse("accounts:admin_verification_requests"))
        self.assertEqual(admin_res.status_code, 200)
        self.assertContains(admin_res, doc_url)
        self.assertContains(admin_res, "Preview Image")


class InWebNotificationTests(TestCase):
    """Test real-time/database in-web notifications across verification, property, chat, and bell APIs."""

    def setUp(self):
        self._temp_media = tempfile.TemporaryDirectory()
        self._override = override_settings(MEDIA_ROOT=self._temp_media.name)
        self._override.enable()

        self.password = "StrongPass!2026"
        self.buyer = User.objects.create_user(
            email="notif_buyer@gharjagga.test",
            username="notif_buyer",
            full_name="Nabin Buyer",
            phone_number="+9779822222221",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.seller = User.objects.create_user(
            email="notif_seller@gharjagga.test",
            username="notif_seller",
            full_name="Sarita Seller",
            phone_number="+9779822222222",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )
        self.admin = User.objects.create_user(
            email="notif_admin@gharjagga.test",
            username="notif_admin",
            full_name="Admin Prabhu",
            phone_number="+9779822222223",
            role=UserRole.ADMIN,
            terms_accepted=True,
            password=self.password,
        )

    def tearDown(self):
        self._override.disable()
        self._temp_media.cleanup()

    def test_seller_verification_notifications_for_admin_and_seller(self):
        self.client.force_login(self.seller)
        self.client.post(
            reverse("accounts:seller_verify_profile"),
            {
                "full_legal_name": "Sarita Seller",
                "date_of_birth": "1994-03-12",
                "id_document": SimpleUploadedFile("cit.pdf", b"%PDF-1.4 id", content_type="application/pdf"),
                "verification_notes": "Submitted clear citizenship document for review.",
            },
            follow=True,
        )
        ver_req = SellerVerificationRequest.objects.get(seller=self.seller)

        # Admin gets notified of pending submission
        admin_notif = Notification.objects.get(recipient=self.admin)
        self.assertEqual(admin_notif.category, NotificationCategory.VERIFICATION)
        self.assertFalse(admin_notif.is_read)
        self.assertIn("New seller verification request", admin_notif.title)

        # Admin rejects request -> Seller receives rejection notification with reason
        self.client.force_login(self.admin)
        self.client.post(
            reverse("accounts:admin_verification_review", args=[ver_req.pk]),
            {"decision": "reject", "rejection_reason": "Back side of citizenship card is missing."},
            follow=True,
        )
        seller_reject_notif = Notification.objects.get(recipient=self.seller)
        self.assertEqual(seller_reject_notif.category, NotificationCategory.VERIFICATION)
        self.assertEqual(seller_reject_notif.level, NotificationLevel.WARNING)
        self.assertIn("rejected", seller_reject_notif.title.lower())
        self.assertIn("Back side of citizenship card is missing.", seller_reject_notif.message)

        # Header bell displays unread count for Seller, and notifications page lists rejection details
        self.client.force_login(self.seller)
        dash_res = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(dash_res.status_code, 200)
        self.assertContains(dash_res, 'id="notif-menu"')
        self.assertEqual(dash_res.context["unread_notifications_count"], 1)
        notif_page = self.client.get(reverse("accounts:notifications_list"))
        self.assertContains(notif_page, "Profile verification rejected")

        # Seller resubmits & Admin approves -> Seller receives approval notification
        self.client.post(
            reverse("accounts:seller_verify_profile"),
            {
                "full_legal_name": "Sarita Seller",
                "date_of_birth": "1994-03-12",
                "id_document": SimpleUploadedFile("cit2.pdf", b"%PDF-1.4 id2", content_type="application/pdf"),
                "verification_notes": "Resubmitted both front and back of citizenship.",
            },
            follow=True,
        )
        ver_req2 = SellerVerificationRequest.objects.filter(seller=self.seller).latest("created_at")
        self.client.force_login(self.admin)
        self.client.post(
            reverse("accounts:admin_verification_review", args=[ver_req2.pk]),
            {"decision": "approve"},
            follow=True,
        )
        approve_notif = Notification.objects.filter(recipient=self.seller).latest("created_at")
        self.assertEqual(approve_notif.level, NotificationLevel.SUCCESS)
        self.assertIn("approved", approve_notif.title.lower())
        self.assertEqual(approve_notif.target_url, reverse("accounts:seller_verify_profile"))

    def test_property_inquiry_report_moderation_and_chat_notifications(self):
        from properties.models import ListingType, Property, PropertyCategory, PropertyReport, PropertyStatus
        from messaging.models import ChatRoom

        prop = Property.objects.create(
            owner=self.seller,
            title="Sunny Modern Home",
            description="Spacious 4BHK family residence in Lalitpur.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            status=PropertyStatus.AVAILABLE,
            price="25000000",
            province="Bagmati Province",
            district="Lalitpur",
            municipality="Lalitpur Metropolitan City",
            city="Jhamsikhel",
            land_area="5 Aana",
            road_access="20 ft Pitched Road",
            latitude="27.674400",
            longitude="85.312300",
            is_approved=True,
        )

        # Buyer submits inquiry -> Seller notified
        self.client.force_login(self.buyer)
        self.client.post(
            reverse("properties:inquire", args=[prop.pk]),
            {
                "name": "Nabin Buyer",
                "email": "notif_buyer@gharjagga.test",
                "phone": "+9779822222221",
                "message": "Is Saturday visit possible?",
            },
        )
        inq_notif = Notification.objects.get(recipient=self.seller, category=NotificationCategory.INQUIRY)
        self.assertIn("Sunny Modern Home", inq_notif.title)

        # Buyer reports listing -> Admin notified
        self.client.post(
            reverse("properties:report", args=[prop.pk]),
            {"reason": "misleading", "details": "Photos look outdated compared to road description."},
        )
        report = PropertyReport.objects.get(property=prop)
        admin_rep_notif = Notification.objects.get(recipient=self.admin, category=NotificationCategory.REPORT)
        self.assertIn("Sunny Modern Home", admin_rep_notif.title)

        # Admin updates report & hides listing -> Reporter and Seller both notified
        self.client.force_login(self.admin)
        self.client.post(
            reverse("accounts:admin_report_update", args=[report.pk]),
            {
                "status": "resolved",
                "admin_notes": "Verified discrepancy; hidden pending seller update.",
                "listing_action": "hide",
            },
        )
        buyer_rep_notif = Notification.objects.get(recipient=self.buyer, category=NotificationCategory.REPORT)
        self.assertIn("Report update", buyer_rep_notif.title)
        seller_mod_notif = Notification.objects.get(recipient=self.seller, category=NotificationCategory.REPORT)
        self.assertIn("Listing hidden", seller_mod_notif.title)

        # Restore approval to test chat notification
        prop.is_approved = True
        prop.save(update_fields=["is_approved"])

        room = ChatRoom.objects.create(property=prop, buyer=self.buyer, seller_or_agent=self.seller)
        self.client.force_login(self.buyer)
        self.client.post(
            reverse("messaging:room", args=[room.pk]),
            {"message": "Hello Sarita, interested in viewing this week."},
        )
        msg_notif = Notification.objects.get(recipient=self.seller, category=NotificationCategory.MESSAGE)
        self.assertIn("Nabin Buyer", msg_notif.title)
        self.assertEqual(msg_notif.target_url, reverse("messaging:room", args=[room.pk]))
        self.assertFalse(msg_notif.is_read)

        # Viewing the chat room automatically marks the message notification read
        self.client.force_login(self.seller)
        room_res = self.client.get(reverse("messaging:room", args=[room.pk]))
        self.assertEqual(room_res.status_code, 200)
        msg_notif.refresh_from_db()
        self.assertTrue(msg_notif.is_read)

    def test_notification_feed_mark_read_delete_and_isolation(self):
        n1 = Notification.objects.create(
            recipient=self.seller,
            category=NotificationCategory.VERIFICATION,
            level=NotificationLevel.SUCCESS,
            title="Approved",
            message="You are verified.",
            target_url=reverse("accounts:seller_verify_profile"),
        )
        n2 = Notification.objects.create(
            recipient=self.seller,
            category=NotificationCategory.INQUIRY,
            level=NotificationLevel.INFO,
            title="Inquiry",
            message="New buyer question.",
        )

        # Cross-user access blocked (404)
        self.client.force_login(self.buyer)
        self.assertEqual(
            self.client.post(reverse("accounts:notification_mark_read", args=[n1.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("accounts:notification_delete", args=[n1.pk])).status_code,
            404,
        )

        # Feed API returns unread count & notifications for seller
        self.client.force_login(self.seller)
        feed = self.client.get(reverse("accounts:notifications_feed")).json()
        self.assertEqual(feed["unread_count"], 2)
        self.assertEqual(len(feed["notifications"]), 2)

        # AJAX mark single notification read
        mark_res = self.client.post(
            reverse("accounts:notification_mark_read", args=[n1.pk]),
            {"action": "read"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(mark_res.status_code, 200)
        self.assertEqual(mark_res.json()["unread_count"], 1)
        n1.refresh_from_db()
        self.assertTrue(n1.is_read)

        # Mark all read
        all_res = self.client.post(
            reverse("accounts:notifications_mark_all_read"),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(all_res.json()["unread_count"], 0)
        n2.refresh_from_db()
        self.assertTrue(n2.is_read)

        # Notifications page loads and delete works
        list_res = self.client.get(reverse("accounts:notifications_list"))
        self.assertEqual(list_res.status_code, 200)
        self.assertContains(list_res, "Approved")
        self.client.post(reverse("accounts:notification_delete", args=[n1.pk]))
        self.assertFalse(Notification.objects.filter(pk=n1.pk).exists())
