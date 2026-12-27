from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import UserRole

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
