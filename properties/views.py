from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import UserRole

from .forms import PropertyForm, PropertyInquiryForm, PropertyReportForm
from .models import Favorite, Property, PropertyDocument, PropertyImage, PropertyStatus

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}


def _has_allowed_extension(filename, allowed):
    name = (filename or "").lower()
    return any(name.endswith(ext) for ext in allowed)


def _validate_uploads(images, documents):
    errors = []
    for img in images:
        if not _has_allowed_extension(img.name, ALLOWED_IMAGE_EXTENSIONS):
            errors.append(f"Unsupported image format: {img.name}")
        elif img.size > 5 * 1024 * 1024:
            errors.append(f"Image '{img.name}' exceeds 5 MB limit.")

    for doc in documents:
        if not _has_allowed_extension(doc.name, ALLOWED_DOC_EXTENSIONS):
            errors.append(f"Unsupported document format: {doc.name}")
        elif doc.size > 10 * 1024 * 1024:
            errors.append(f"Document '{doc.name}' exceeds 10 MB limit.")
    return errors


@role_required(UserRole.SELLER)
def seller_add_property(request):
    initial = {}
    prefill_title = request.GET.get("title", "").strip()
    if prefill_title:
        initial["title"] = prefill_title
    initial.setdefault("latitude", "27.717200")
    initial.setdefault("longitude", "85.324000")
    initial.setdefault("pinned_location", "Kathmandu, Bagmati Province, Nepal")

    if request.method == "POST":
        form = PropertyForm(request.POST)
        images = request.FILES.getlist("images")
        documents = request.FILES.getlist("documents")
        upload_errors = _validate_uploads(images, documents)

        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                prop = form.save(commit=False)
                prop.owner = request.user
                prop.status = PropertyStatus.AVAILABLE
                prop.save()

                for idx, img in enumerate(images):
                    PropertyImage.objects.create(
                        property=prop,
                        image=img,
                        is_primary=(idx == 0),
                    )

                doc_title = form.cleaned_data.get("document_title", "").strip()
                for doc in documents:
                    PropertyDocument.objects.create(
                        property=prop,
                        document=doc,
                        title=doc_title or doc.name,
                    )

            messages.success(
                request,
                f"Property '{prop.title}' is now published and visible to buyers!",
            )
            return redirect("accounts:seller_listings")

        for err in upload_errors:
            messages.error(request, err)
        if form.errors:
            messages.error(request, "Please review the highlighted fields before submitting.")
    else:
        form = PropertyForm(initial=initial)

    return render(
        request,
        "seller_section/seller_add_property.html",
        {
            "form": form,
            "is_edit": False,
            "active_nav": "dashboard",
            "active_dash": "add_property",
        },
    )


@role_required(UserRole.SELLER)
def seller_manage_properties(request):
    """Seller split-view property manager (cards + interactive Leaflet price map)."""
    query = request.GET.get("q", "").strip()
    listing_type = request.GET.get("listing_type", "").strip()
    status_filter = request.GET.get("status", "").strip()
    sort_by = request.GET.get("sort", "latest").strip()

    qs = Property.objects.filter(owner=request.user).prefetch_related("images")

    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(pinned_location__icontains=query)
            | Q(city__icontains=query)
            | Q(address__icontains=query)
        )
    if listing_type in {"sale", "rent"}:
        qs = qs.filter(listing_type=listing_type)
    if status_filter in {"available", "sold"}:
        qs = qs.filter(status=status_filter)

    if sort_by == "price_asc":
        qs = qs.order_by("price", "-created_at")
    elif sort_by == "price_desc":
        qs = qs.order_by("-price", "-created_at")
    else:
        sort_by = "latest"
        qs = qs.order_by("-created_at")

    properties_list = list(qs)
    map_properties = [
        {
            "id": p.pk,
            "title": p.title,
            "price": p.price_display,
            "listing_type": p.get_listing_type_display(),
            "status": p.get_status_display(),
            "status_key": p.status,
            "bedrooms": p.bedrooms,
            "bathrooms": p.bathrooms,
            "land_area": p.land_area,
            "location": p.location,
            "lat": float(p.latitude),
            "lng": float(p.longitude),
            "image_url": p.primary_image_url,
            "detail_url": p.get_absolute_url(),
        }
        for p in properties_list
    ]

    return render(
        request,
        "seller_section/seller_manage_properties.html",
        {
            "properties": properties_list,
            "map_properties": map_properties,
            "search_query": query,
            "listing_type": listing_type,
            "status_filter": status_filter,
            "sort_by": sort_by,
            "active_nav": "dashboard",
            "active_dash": "listings",
        },
    )


@role_required(UserRole.SELLER)
def seller_edit_property(request, pk):
    """Edit an existing property owned by the signed-in seller."""
    prop = get_object_or_404(Property, pk=pk, owner=request.user)

    if request.method == "POST":
        form = PropertyForm(request.POST, instance=prop)
        images = request.FILES.getlist("images")
        documents = request.FILES.getlist("documents")
        upload_errors = _validate_uploads(images, documents)

        if form.is_valid() and not upload_errors:
            with transaction.atomic():
                prop = form.save()
                has_primary = prop.images.filter(is_primary=True).exists()
                for idx, img in enumerate(images):
                    PropertyImage.objects.create(
                        property=prop,
                        image=img,
                        is_primary=(not has_primary and idx == 0),
                    )
                doc_title = form.cleaned_data.get("document_title", "").strip()
                for doc in documents:
                    PropertyDocument.objects.create(
                        property=prop,
                        document=doc,
                        title=doc_title or doc.name,
                    )

            messages.success(request, f"Property '{prop.title}' has been updated.")
            return redirect("accounts:seller_listings")

        for err in upload_errors:
            messages.error(request, err)
        if form.errors:
            messages.error(request, "Please review the highlighted fields before saving.")
    else:
        form = PropertyForm(instance=prop)

    return render(
        request,
        "seller_section/seller_add_property.html",
        {
            "form": form,
            "property": prop,
            "is_edit": True,
            "active_nav": "dashboard",
            "active_dash": "listings",
        },
    )


@role_required(UserRole.SELLER)
@require_POST
def seller_toggle_status(request, pk):
    """Toggle a seller's property status between Available and Sold."""
    prop = get_object_or_404(Property, pk=pk, owner=request.user)
    if prop.status == PropertyStatus.SOLD:
        prop.status = PropertyStatus.AVAILABLE
        messages.success(request, f"'{prop.title}' marked as Available.")
    else:
        prop.status = PropertyStatus.SOLD
        messages.success(request, f"'{prop.title}' marked as Sold.")
    prop.save(update_fields=["status", "updated_at"])
    return redirect("accounts:seller_listings")


@role_required(UserRole.SELLER)
@require_POST
def seller_delete_property(request, pk):
    """Delete a seller's property listing."""
    prop = get_object_or_404(Property, pk=pk, owner=request.user)
    title = prop.title
    prop.delete()
    messages.info(request, f"Property '{title}' has been deleted.")
    return redirect("accounts:seller_listings")


def _can_view_property(user, prop):
    if prop.is_public:
        return True
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.role == UserRole.ADMIN:
        return True
    return prop.owner_id == user.pk or prop.agent_id == user.pk


def property_detail(request, pk):
    """Display full property details, gallery, owner/agent info, actions, and Leaflet map."""
    prop = get_object_or_404(
        Property.objects.select_related("owner", "agent").prefetch_related("images"),
        pk=pk,
    )
    if not _can_view_property(request.user, prop):
        raise Http404("Property listing is not publicly available.")

    is_favorited = False
    initial_inquiry = {}
    if request.user.is_authenticated:
        is_favorited = Favorite.objects.filter(user=request.user, property=prop).exists()
        initial_inquiry = {
            "name": request.user.display_name,
            "email": request.user.email,
            "phone": request.user.phone_number,
        }

    return render(
        request,
        "properties/property_detail.html",
        {
            "property": prop,
            "is_favorited": is_favorited,
            "inquiry_form": PropertyInquiryForm(initial=initial_inquiry),
            "report_form": PropertyReportForm(),
            "active_nav": "buy",
        },
    )


@login_required
@require_POST
def toggle_favorite(request, pk):
    """Toggle a public property in the signed-in user's favorites."""
    prop = get_object_or_404(Property, pk=pk)
    if not _can_view_property(request.user, prop):
        raise Http404("Property listing is not available.")

    favorite, created = Favorite.objects.get_or_create(user=request.user, property=prop)
    if created:
        messages.success(request, f"Saved '{prop.title}' to your favourites.")
    else:
        favorite.delete()
        messages.info(request, f"Removed '{prop.title}' from your favourites.")
    return redirect("properties:detail", pk=prop.pk)


@require_POST
def submit_inquiry(request, pk):
    """Submit an inquiry on an approved and available property."""
    prop = get_object_or_404(Property, pk=pk)
    if not prop.is_public:
        raise Http404("Property listing is not accepting inquiries.")

    form = PropertyInquiryForm(request.POST)
    if form.is_valid():
        inquiry = form.save(commit=False)
        inquiry.property = prop
        if request.user.is_authenticated:
            inquiry.sender = request.user
        inquiry.save()
        messages.success(request, "Your inquiry has been sent to the property owner.")
    else:
        messages.error(request, "Please fill in all inquiry fields with valid details.")
    return redirect("properties:detail", pk=prop.pk)


@login_required
@require_POST
def submit_report(request, pk):
    """Submit a moderation report on a public property listing."""
    prop = get_object_or_404(Property, pk=pk)
    if not prop.is_public:
        raise Http404("Property listing not found.")

    form = PropertyReportForm(request.POST)
    if form.is_valid():
        report = form.save(commit=False)
        report.property = prop
        report.reporter = request.user
        report.save()
        messages.success(request, "Thank you. Your report has been recorded for review.")
    else:
        messages.error(request, "Please choose a valid report reason.")
    return redirect("properties:detail", pk=prop.pk)
