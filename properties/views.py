from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required
from accounts.models import UserRole

from .forms import PropertyForm
from .models import Property, PropertyDocument, PropertyImage, PropertyStatus

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}


def _has_allowed_extension(filename, allowed):
    name = (filename or "").lower()
    return any(name.endswith(ext) for ext in allowed)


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

        upload_errors = []
        for img in images:
            if not _has_allowed_extension(img.name, ALLOWED_IMAGE_EXTENSIONS):
                upload_errors.append(f"Unsupported image format: {img.name}")
            elif img.size > 5 * 1024 * 1024:
                upload_errors.append(f"Image '{img.name}' exceeds 5 MB limit.")

        for doc in documents:
            if not _has_allowed_extension(doc.name, ALLOWED_DOC_EXTENSIONS):
                upload_errors.append(f"Unsupported document format: {doc.name}")
            elif doc.size > 10 * 1024 * 1024:
                upload_errors.append(f"Document '{doc.name}' exceeds 10 MB limit.")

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
            return redirect("accounts:seller_dashboard")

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
            "active_nav": "dashboard",
            "active_dash": "add_property",
        },
    )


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
