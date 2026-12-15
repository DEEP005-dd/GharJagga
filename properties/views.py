from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import UserRole

from .forms import PropertyForm
from .models import Property, PropertyDocument, PropertyImage, PropertyStatus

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


def property_detail(request, pk):
    """Display full property details, gallery, owner contact, and interactive Leaflet map."""
    prop = get_object_or_404(
        Property.objects.select_related("owner").prefetch_related("images"),
        pk=pk,
    )
    return render(
        request,
        "properties/property_detail.html",
        {
            "property": prop,
            "active_nav": "buy",
        },
    )
