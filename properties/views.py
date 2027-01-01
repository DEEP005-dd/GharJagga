from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import Notification, NotificationCategory, NotificationLevel, UserRole
from accounts.notifications import notify_admins, notify_user

from .forms import (
    PropertyForm,
    PropertyInquiryForm,
    PropertyReportForm,
    PropertyReportReviewForm,
)
from .models import (
    Favorite,
    Property,
    PropertyImage,
    PropertyReport,
    PropertyStatus,
    ReportReason,
    ReportStatus,
)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_PROPERTY_PHOTOS = 7


def _has_allowed_extension(filename, allowed):
    name = (filename or "").lower()
    return any(name.endswith(ext) for ext in allowed)


def _validate_uploads(images):
    errors = []
    if len(images) > MAX_PROPERTY_PHOTOS:
        errors.append(
            f"You can upload at most {MAX_PROPERTY_PHOTOS} photos at a time ({len(images)} selected)."
        )
    for img in images:
        if not _has_allowed_extension(img.name, ALLOWED_IMAGE_EXTENSIONS):
            errors.append(f"Unsupported image format: {img.name}")
        elif img.size > 5 * 1024 * 1024:
            errors.append(f"Image '{img.name}' exceeds 5 MB limit.")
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
        upload_errors = _validate_uploads(images)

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


def build_map_properties_payload(properties_iterable):
    """Serialize Property instances into safe JSON marker objects for Leaflet maps."""
    payload = []
    for p in properties_iterable:
        if p.latitude is None or p.longitude is None:
            continue
        payload.append(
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
        )
    return payload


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
    map_properties = build_map_properties_payload(properties_list)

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
        upload_errors = _validate_uploads(images)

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


def _get_user_my_reports_url(user):
    if user.is_superuser or user.role == UserRole.ADMIN:
        return f"{reverse('accounts:admin_activity')}#my-reports"
    if user.role == UserRole.SELLER:
        return f"{reverse('accounts:seller_activity')}#my-reports"
    if user.role == UserRole.AGENT:
        return f"{reverse('accounts:agent_dashboard')}#my-reports"
    return f"{reverse('accounts:buyer_activity')}#my-reports"


def property_detail(request, pk):
    """Display full property details, gallery, owner/agent info, actions, and Leaflet map."""
    prop = get_object_or_404(
        Property.objects.select_related("owner", "agent").prefetch_related("images"),
        pk=pk,
    )
    if not _can_view_property(request.user, prop):
        raise Http404("Property listing is not publicly available.")

    is_favorited = False
    user_active_report = None
    my_reports_url = ""
    initial_inquiry = {}
    if request.user.is_authenticated:
        is_favorited = Favorite.objects.filter(user=request.user, property=prop).exists()
        if request.user.pk in {prop.owner_id, prop.agent_id}:
            Notification.objects.filter(
                recipient=request.user,
                category=NotificationCategory.INQUIRY,
                target_url=reverse("properties:detail", args=[prop.pk]),
                is_read=False,
            ).update(is_read=True, read_at=timezone.now())
        user_active_report = PropertyReport.objects.filter(
            property=prop,
            reporter=request.user,
            status__in=[ReportStatus.PENDING, ReportStatus.UNDER_REVIEW],
        ).first()
        my_reports_url = _get_user_my_reports_url(request.user)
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
            "user_active_report": user_active_report,
            "my_reports_url": my_reports_url,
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

        sender_id = request.user.pk if request.user.is_authenticated else None
        recipients = []
        if prop.owner_id != sender_id:
            recipients.append(prop.owner)
        if prop.agent_id and prop.agent_id != sender_id and prop.agent_id != prop.owner_id:
            recipients.append(prop.agent)
        for recipient in recipients:
            notify_user(
                recipient,
                title=f"New inquiry on '{prop.title}'",
                message=f"{inquiry.name} ({inquiry.email}) sent an inquiry for {prop.title}.",
                category=NotificationCategory.INQUIRY,
                level=NotificationLevel.INFO,
                target_url=reverse("properties:detail", args=[prop.pk]),
            )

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

    if prop.owner_id == request.user.pk:
        messages.info(request, "You cannot report your own property listing.")
        return redirect("properties:detail", pk=prop.pk)

    existing_open = PropertyReport.objects.filter(
        property=prop,
        reporter=request.user,
        status__in=[ReportStatus.PENDING, ReportStatus.UNDER_REVIEW],
    ).first()
    if existing_open:
        messages.info(
            request,
            f"You already submitted a report on this listing (Status: {existing_open.get_status_display()}).",
        )
        return redirect("properties:detail", pk=prop.pk)

    form = PropertyReportForm(request.POST)
    if form.is_valid():
        report = form.save(commit=False)
        report.property = prop
        report.reporter = request.user
        report.status = ReportStatus.PENDING
        report.save()
        notify_admins(
            title=f"Listing reported: '{prop.title}'",
            message=f"{request.user.display_name} reported '{prop.title}' ({report.get_reason_display()}).",
            category=NotificationCategory.REPORT,
            level=NotificationLevel.WARNING,
            target_url=reverse("accounts:admin_moderation_queue"),
            exclude_user_id=request.user.pk,
        )
        messages.success(
            request,
            "Thank you. Your listing report has been submitted for administrator review.",
        )
    else:
        error_msg = next(
            (errs[0] for errs in form.errors.values() if errs),
            "Please select a valid report reason and provide details.",
        )
        messages.error(request, error_msg)
    return redirect("properties:detail", pk=prop.pk)


@login_required
@require_POST
def delete_my_report(request, pk):
    """Allow the user who submitted a listing report to delete it."""
    report = get_object_or_404(
        PropertyReport.objects.select_related("property"),
        pk=pk,
        reporter=request.user,
    )
    prop_title = report.property.title
    report.delete()
    messages.info(request, f"Your report on '{prop_title}' has been deleted.")

    next_url = request.POST.get("next", "").strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect(_get_user_my_reports_url(request.user))


@role_required(UserRole.ADMIN)
def admin_moderation_queue(request):
    """Administrator dashboard view to inspect reported listings and update report status."""
    status_filter = request.GET.get("status", "").strip()
    reason_filter = request.GET.get("reason", "").strip()
    query = request.GET.get("q", "").strip()

    all_reports = PropertyReport.objects.all()
    summary_counts = {
        "total": all_reports.count(),
        "pending": all_reports.filter(status=ReportStatus.PENDING).count(),
        "under_review": all_reports.filter(status=ReportStatus.UNDER_REVIEW).count(),
        "resolved": all_reports.filter(status=ReportStatus.RESOLVED).count(),
        "dismissed": all_reports.filter(status=ReportStatus.DISMISSED).count(),
    }

    qs = PropertyReport.objects.select_related(
        "property",
        "property__owner",
        "reporter",
        "reviewed_by",
    )

    valid_statuses = {choice[0] for choice in ReportStatus.choices}
    valid_reasons = {choice[0] for choice in ReportReason.choices}

    if status_filter in valid_statuses:
        qs = qs.filter(status=status_filter)
    else:
        status_filter = ""

    if reason_filter in valid_reasons:
        qs = qs.filter(reason=reason_filter)
    else:
        reason_filter = ""

    if query:
        qs = qs.filter(
            Q(property__title__icontains=query)
            | Q(property__city__icontains=query)
            | Q(property__pinned_location__icontains=query)
            | Q(reporter__full_name__icontains=query)
            | Q(reporter__email__icontains=query)
            | Q(details__icontains=query)
            | Q(admin_notes__icontains=query)
        )

    reports = list(qs)
    for item in reports:
        item.review_form = PropertyReportReviewForm(
            instance=item,
            auto_id=f"report_{item.pk}_%s",
        )

    return render(
        request,
        "dashboards/admin_moderation.html",
        {
            "active_nav": "dashboard",
            "active_dash": "moderation",
            "is_admin_shell": True,
            "reports": reports,
            "summary_counts": summary_counts,
            "status_filter": status_filter,
            "reason_filter": reason_filter,
            "search_query": query,
            "status_choices": ReportStatus.choices,
            "reason_choices": ReportReason.choices,
        },
    )


@role_required(UserRole.ADMIN)
@require_POST
def admin_report_update(request, pk):
    """Allow an administrator to update report status, review notes, and optional listing visibility."""
    report = get_object_or_404(
        PropertyReport.objects.select_related("property"),
        pk=pk,
    )
    form = PropertyReportReviewForm(request.POST, instance=report)
    if form.is_valid():
        updated_report = form.save(commit=False)
        updated_report.reviewed_by = request.user
        updated_report.reviewed_at = timezone.now()
        updated_report.save()

        listing_action = form.cleaned_data.get("listing_action")
        if listing_action == "hide" and report.property.is_approved:
            report.property.is_approved = False
            report.property.save(update_fields=["is_approved", "updated_at"])
            if report.property.owner_id != request.user.pk:
                notify_user(
                    report.property.owner,
                    title=f"Listing hidden: '{report.property.title}'",
                    message=f"Your property '{report.property.title}' was hidden following a moderation review.",
                    category=NotificationCategory.REPORT,
                    level=NotificationLevel.WARNING,
                    target_url=reverse("accounts:seller_listings"),
                )
        elif listing_action == "approve" and not report.property.is_approved:
            report.property.is_approved = True
            report.property.save(update_fields=["is_approved", "updated_at"])
            if report.property.owner_id != request.user.pk:
                notify_user(
                    report.property.owner,
                    title=f"Listing restored: '{report.property.title}'",
                    message=f"Your property '{report.property.title}' is approved and visible again.",
                    category=NotificationCategory.REPORT,
                    level=NotificationLevel.SUCCESS,
                    target_url=reverse("accounts:seller_listings"),
                )

        if report.reporter and report.reporter_id != request.user.pk:
            notify_user(
                report.reporter,
                title=f"Report update: '{report.property.title}'",
                message=f"An administrator updated your report status to '{updated_report.get_status_display()}'.",
                category=NotificationCategory.REPORT,
                level=NotificationLevel.INFO,
                target_url=_get_user_my_reports_url(report.reporter),
            )

        messages.success(
            request,
            f"Report #{updated_report.pk} marked as '{updated_report.get_status_display()}'.",
        )
    else:
        messages.error(request, "Could not update report status. Please check the submitted values.")

    return redirect("accounts:admin_moderation_queue")
