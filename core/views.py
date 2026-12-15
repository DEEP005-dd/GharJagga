from django.contrib.auth import get_user_model
from django.db.models import Q
from django.shortcuts import render

from properties.models import Property, PropertyStatus

NEPAL_LOCATIONS = [
    "Kathmandu",
    "Lalitpur",
    "Bhaktapur",
    "Pokhara",
    "Chitwan",
    "Biratnagar",
    "Butwal",
    "Dharan",
]

PROPERTY_CATEGORIES = [
    {
        "slug": "houses",
        "name": "Houses",
        "subtitle": "Modern family homes & bungalows",
        "icon": "home",
    },
    {
        "slug": "land",
        "name": "Land",
        "subtitle": "Residential & commercial plots (Aana / Ropani)",
        "icon": "map-pin",
    },
    {
        "slug": "apartments",
        "name": "Apartments",
        "subtitle": "Gated high-rise & serviced residences",
        "icon": "building",
    },
    {
        "slug": "flats",
        "name": "Flats",
        "subtitle": "Independent floors for families",
        "icon": "layers",
    },
    {
        "slug": "rooms",
        "name": "Rooms",
        "subtitle": "Single & shared rooms for students & pros",
        "icon": "door",
    },
]


def home(request):
    """Render Gharjagga's public-facing marketplace landing page."""
    featured_properties = (
        Property.objects.filter(status=PropertyStatus.AVAILABLE)
        .prefetch_related("images")[:6]
    )
    featured_agents = []

    context = {
        "active_nav": "home",
        "locations": NEPAL_LOCATIONS,
        "categories": PROPERTY_CATEGORIES,
        "featured_properties": featured_properties,
        "featured_agents": featured_agents,
    }
    return render(request, "core/home.html", context)


def buy_property(request):
    """Public property search & browse page."""
    query = request.GET.get("q", "").strip()
    location = request.GET.get("location", "").strip()
    category = request.GET.get("category", "").strip()

    qs = Property.objects.filter(status=PropertyStatus.AVAILABLE).prefetch_related("images")
    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(pinned_location__icontains=query)
            | Q(city__icontains=query)
            | Q(address__icontains=query)
            | Q(description__icontains=query)
        )
    if location:
        qs = qs.filter(
            Q(city__icontains=location)
            | Q(pinned_location__icontains=location)
            | Q(address__icontains=location)
        )
    if category:
        qs = qs.filter(category=category)

    context = {
        "active_nav": "buy",
        "page_title": "Buy & Rent Properties in Nepal",
        "page_subtitle": "Browse verified houses, land, apartments, flats, and rooms across Nepal.",
        "locations": NEPAL_LOCATIONS,
        "categories": PROPERTY_CATEGORIES,
        "search_query": query,
        "selected_location": location,
        "selected_category": category,
        "properties": qs,
    }
    return render(request, "core/buy.html", context)


def sell_property(request):
    """Information & CTA page for property owners looking to list on Gharjagga."""
    context = {
        "active_nav": "sell",
        "page_title": "Sell or Rent Your Property",
        "page_subtitle": "Reach genuine buyers and tenants across Nepal with AI-assisted pricing and verified moderation.",
        "badge": "For Property Owners",
    }
    return render(request, "core/info_page.html", context)


def agents_directory(request):
    """Public directory of verified real estate agents (empty state until agents app is built)."""
    context = {
        "active_nav": "agents",
        "page_title": "Verified Real Estate Agents",
        "page_subtitle": "Connect with trusted local property consultants across Kathmandu Valley, Pokhara, and beyond.",
        "agents": [],
    }
    return render(request, "core/agents.html", context)


def about_us(request):
    """About Gharjagga mission, platform capabilities, team, locations, and contact details."""
    User = get_user_model()
    context = {
        "active_nav": "about",
        "page_title": "About Gharjagga",
        "page_subtitle": "Building a transparent, intelligent, and map-first real estate marketplace for Nepal.",
        "locations": NEPAL_LOCATIONS,
        "total_users": User.objects.count(),
        "verified_agents_count": User.objects.filter(role="agent", is_verified=True).count(),
        "cities_count": len(NEPAL_LOCATIONS),
    }
    return render(request, "core/about.html", context)


def login_placeholder(request):
    """Placeholder route for Login link (authentication will be implemented in Accounts stage)."""
    context = {
        "active_nav": "login",
        "page_title": "Sign In to Gharjagga",
        "page_subtitle": "Account authentication is scheduled for the next development stage.",
        "badge": "Coming Next — Accounts Module",
        "is_auth_placeholder": True,
    }
    return render(request, "core/info_page.html", context)


def register_placeholder(request):
    """Placeholder route for Register link (registration will be implemented in Accounts stage)."""
    context = {
        "active_nav": "register",
        "page_title": "Create a Gharjagga Account",
        "page_subtitle": "Buyer, owner, and agent registration will be enabled when the Accounts module is implemented.",
        "badge": "Coming Next — Accounts Module",
        "is_auth_placeholder": True,
    }
    return render(request, "core/info_page.html", context)
