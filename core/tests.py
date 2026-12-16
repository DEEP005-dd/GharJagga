from django.test import TestCase
from django.urls import reverse


class PublicWebsiteTests(TestCase):
    """Verify all Stage 2 public routes, landing sections, and empty states."""

    def test_all_navigation_routes_return_200(self):
        route_names = [
            "core:home",
            "core:buy",
            "core:sell",
            "core:about",
            "core:login",
            "core:register",
        ]
        for name in route_names:
            response = self.client.get(reverse(name), follow=True)
            self.assertEqual(response.status_code, 200, f"Failed for {name}")

        home_res = self.client.get(reverse("core:home"))
        self.assertContains(home_res, reverse("core:agents"))
        with self.assertRaises(NotImplementedError):
            self.client.get(reverse("core:agents"))

    def test_home_page_contains_required_sections_and_empty_state(self):
        response = self.client.get(reverse("core:home"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")

        expected_phrases = [
            "Find Your Perfect Property in Nepal",
            "Featured Properties",
            "No Properties Listed Yet",
            "Property Categories",
            "Houses",
            "Land",
            "Apartments",
            "Flats",
            "Rooms",
            "How Gharjagga Works",
            "Why Choose Gharjagga",
            "Featured Agents",
            "Frequently Asked Questions",
            "List Your Property",
        ]
        for phrase in expected_phrases:
            self.assertIn(phrase, content)

    def test_buy_page_accepts_search_query_parameters(self):
        response = self.client.get(
            reverse("core:buy"),
            {"q": "Jhamsikhel", "location": "Lalitpur", "category": "houses"},
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("Jhamsikhel", content)
        self.assertIn("Lalitpur", content)
        self.assertIn("No Properties Match Your Search", content)

    def test_about_page_contains_all_blueprint_sections(self):
        response = self.client.get(reverse("core:about"))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        sections = [
            "Who We Are",
            "Vision, Mission &amp; Values",
            "Our Services",
            "Why Choose Gharjagga",
            "Our Achievements",
            "Meet Our Team",
            "How We Work",
            "Trust &amp; Transparency",
            "Client Testimonials",
            "Our Locations Across Nepal",
            "Partners &amp; Technology Stack",
            "support@gharjagga.com.np",
        ]
        for heading in sections:
            self.assertIn(heading, content)
