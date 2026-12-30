from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from properties.forms import PropertySearchForm
from properties.models import Property, PropertyStatus
from properties.views import build_map_properties_payload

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
        Property.objects.filter(status=PropertyStatus.AVAILABLE, is_approved=True)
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
    """Public property discovery with validated Django ORM filters, sorting, and pagination."""
    form = PropertySearchForm(request.GET)
    qs = (
        Property.objects.filter(status=PropertyStatus.AVAILABLE, is_approved=True)
        .select_related("owner", "agent")
        .prefetch_related("images")
    )

    search_query = ""
    selected_location = ""
    selected_category = ""
    sort_by = "newest"
    has_active_filters = False

    if form.is_valid():
        data = form.cleaned_data
        search_query = (data.get("q") or "").strip()
        selected_location = (data.get("location") or "").strip()
        selected_category = (data.get("category") or "").strip()
        listing_type = (data.get("listing_type") or "").strip()
        province = (data.get("province") or "").strip()
        district = (data.get("district") or "").strip()
        municipality = (data.get("municipality") or "").strip()
        min_price = data.get("min_price")
        max_price = data.get("max_price")
        area = (data.get("area") or "").strip()
        min_area_sqft = data.get("min_area_sqft")
        road_access = (data.get("road_access") or "").strip()
        bedrooms = data.get("bedrooms")
        sort_by = data.get("sort") or "newest"

        if search_query:
            qs = qs.filter(
                Q(title__icontains=search_query)
                | Q(description__icontains=search_query)
                | Q(pinned_location__icontains=search_query)
                | Q(city__icontains=search_query)
                | Q(district__icontains=search_query)
                | Q(municipality__icontains=search_query)
                | Q(province__icontains=search_query)
                | Q(address__icontains=search_query)
                | Q(facilities__icontains=search_query)
            )
        if selected_category:
            qs = qs.filter(category=selected_category)
        if listing_type:
            qs = qs.filter(listing_type=listing_type)
        if province:
            qs = qs.filter(Q(province__icontains=province) | Q(pinned_location__icontains=province))
        if district:
            qs = qs.filter(
                Q(district__icontains=district)
                | Q(city__icontains=district)
                | Q(pinned_location__icontains=district)
            )
        if municipality:
            qs = qs.filter(
                Q(municipality__icontains=municipality)
                | Q(city__icontains=municipality)
                | Q(pinned_location__icontains=municipality)
                | Q(address__icontains=municipality)
            )
        if selected_location:
            qs = qs.filter(
                Q(city__icontains=selected_location)
                | Q(district__icontains=selected_location)
                | Q(municipality__icontains=selected_location)
                | Q(province__icontains=selected_location)
                | Q(pinned_location__icontains=selected_location)
                | Q(address__icontains=selected_location)
            )
        if min_price is not None:
            qs = qs.filter(price__gte=min_price)
        if max_price is not None:
            qs = qs.filter(price__lte=max_price)
        if area:
            qs = qs.filter(land_area__icontains=area)
        if min_area_sqft is not None:
            qs = qs.filter(area_sqft__gte=min_area_sqft)
        if road_access:
            qs = qs.filter(road_access__icontains=road_access)
        if bedrooms is not None:
            qs = qs.filter(bedrooms__gte=bedrooms)

        has_active_filters = any(
            [
                search_query,
                selected_category,
                listing_type,
                province,
                district,
                municipality,
                selected_location,
                min_price is not None,
                max_price is not None,
                area,
                min_area_sqft is not None,
                road_access,
                bedrooms is not None,
            ]
        )

        if sort_by == "price_asc":
            qs = qs.order_by("price", "-created_at")
        elif sort_by == "price_desc":
            qs = qs.order_by("-price", "-created_at")
        else:
            sort_by = "newest"
            qs = qs.order_by("-created_at", "-id")
    else:
        qs = qs.none()

    paginator = Paginator(qs, 9)
    page_obj = paginator.get_page(request.GET.get("page"))

    query_params = request.GET.copy()
    query_params.pop("page", None)
    pagination_query = query_params.urlencode()

    context = {
        "active_nav": "buy",
        "page_title": "Buy & Rent Properties in Nepal",
        "page_subtitle": "Browse approved and available houses, land, apartments, flats, and rooms across Nepal.",
        "form": form,
        "locations": NEPAL_LOCATIONS,
        "categories": PROPERTY_CATEGORIES,
        "search_query": search_query,
        "selected_location": selected_location,
        "selected_category": selected_category,
        "sort_by": sort_by,
        "has_active_filters": has_active_filters,
        "page_obj": page_obj,
        "properties": page_obj.object_list,
        "map_properties": build_map_properties_payload(page_obj.object_list),
        "total_results": paginator.count,
        "pagination_query": pagination_query,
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
    raise NotImplementedError("Agents directory is not implemented yet.")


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
