import mimetypes
import os

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import (
    AdminVerificationDecisionForm,
    CustomPasswordChangeForm,
    LoginForm,
    ProfileUpdateForm,
    RegistrationForm,
    SellerVerificationRequestForm,
    UserSuspensionForm,
)
from .models import (
    Notification,
    NotificationCategory,
    NotificationLevel,
    SellerVerificationRequest,
    SellerVerificationStatus,
    UserRole,
)
from .notifications import notify_admins, notify_user, serialize_notification
from .services import (
    get_admin_dashboard_context,
    get_admin_user_detail_context,
    get_agent_dashboard_context,
    get_buyer_dashboard_context,
    get_seller_dashboard_context,
    get_seller_profile_stats,
)
from properties.views import (
    admin_moderation_queue as properties_admin_moderation_queue,
    admin_report_update as properties_admin_report_update,
    seller_add_property as properties_seller_add_property,
    seller_delete_property as properties_seller_delete_property,
    seller_edit_property as properties_seller_edit_property,
    seller_manage_properties as properties_seller_manage_properties,
    seller_toggle_status as properties_seller_toggle_status,
)


def register_view(request):
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url_name())

    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
            messages.success(
                request,
                f"Welcome to Gharjagga, {user.display_name}! Your {user.get_role_display()} account has been created.",
            )
            return redirect(user.get_dashboard_url_name())
        messages.error(request, "Please correct the highlighted errors below.")
    else:
        form = RegistrationForm()

    return render(
        request,
        "accounts/register.html",
        {"form": form, "active_nav": "register"},
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url_name())

    next_url = request.GET.get("next") or request.POST.get("next") or ""

    if request.method == "POST":
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)

            if form.cleaned_data.get("remember_me"):
                request.session.set_expiry(settings.SESSION_COOKIE_AGE)
            else:
                request.session.set_expiry(0)

            messages.success(request, f"Signed in as {user.display_name}.")
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect(user.get_dashboard_url_name())
        if getattr(form, "suspension_info", None):
            messages.error(request, "Sign-in blocked: your account is currently suspended.")
        else:
            messages.error(request, "Sign-in failed. Please check your credentials.")
    else:
        form = LoginForm(request=request)

    suspension_info = getattr(form, "suspension_info", None) or request.session.pop(
        "suspension_info", None
    )

    return render(
        request,
        "accounts/login.html",
        {
            "form": form,
            "suspension_info": suspension_info,
            "next": next_url,
            "active_nav": "login",
        },
    )


@login_required
@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been securely signed out.")
    return redirect("core:home")


@login_required
def dashboard_redirect_view(request):
    return redirect(request.user.get_dashboard_url_name())


@role_required(UserRole.BUYER)
def buyer_dashboard(request):
    context = {"active_nav": "dashboard", "active_dash": "overview"}
    context.update(get_buyer_dashboard_context(request.user))
    return render(request, "dashboards/buyer_dashboard.html", context)


@role_required(UserRole.BUYER)
def buyer_activity(request):
    context = {"active_nav": "dashboard", "active_dash": "activity"}
    context.update(get_buyer_dashboard_context(request.user))
    return render(request, "dashboards/buyer_activity.html", context)


@role_required(UserRole.SELLER)
def seller_dashboard(request):
    context = {"active_nav": "dashboard", "active_dash": "overview"}
    context.update(get_seller_dashboard_context(request.user))
    return render(request, "dashboards/seller_dashboard.html", context)


@role_required(UserRole.SELLER)
def seller_activity(request):
    context = {"active_nav": "dashboard", "active_dash": "activity"}
    context.update(get_seller_dashboard_context(request.user))
    return render(request, "dashboards/seller_activity.html", context)


@role_required(UserRole.AGENT)
def agent_dashboard(request):
    context = {"active_nav": "dashboard", "active_dash": "overview"}
    context.update(get_agent_dashboard_context(request.user))
    return render(request, "dashboards/agent_dashboard.html", context)


@role_required(UserRole.ADMIN)
def admin_dashboard(request):
    context = {"active_nav": "dashboard", "active_dash": "overview"}
    context.update(get_admin_dashboard_context(request.user))
    return render(request, "dashboards/admin_dashboard.html", context)


@role_required(UserRole.ADMIN)
def admin_activity(request):
    context = {"active_nav": "dashboard", "active_dash": "activity"}
    context.update(get_admin_dashboard_context(request.user))
    return render(request, "dashboards/admin_activity.html", context)


@role_required(UserRole.ADMIN)
def admin_users(request):
    """Dedicated admin page listing all registered users with search, filters, and pagination."""
    UserModel = get_user_model()
    query = request.GET.get("q", "").strip()
    role_filter = request.GET.get("role", "").strip()
    status_filter = request.GET.get("status", "").strip()

    all_users = UserModel.objects.all()
    summary_counts = {
        "total": all_users.count(),
        "verified": all_users.filter(is_verified=True).count(),
        "pending": all_users.filter(is_verified=False).count(),
        "suspended": all_users.filter(is_suspended=True, suspended_until__gt=timezone.now()).count(),
        "active": all_users.filter(is_active=True).count(),
    }

    qs = all_users.order_by("-date_joined")
    if query:
        qs = qs.filter(
            Q(full_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone_number__icontains=query)
            | Q(username__icontains=query)
        )

    valid_roles = {c[0] for c in UserRole.choices}
    if role_filter in valid_roles:
        qs = qs.filter(role=role_filter)
    else:
        role_filter = ""

    if status_filter == "verified":
        qs = qs.filter(is_verified=True)
    elif status_filter == "pending":
        qs = qs.filter(is_verified=False)
    elif status_filter == "active":
        qs = qs.filter(is_active=True)
    elif status_filter == "inactive":
        qs = qs.filter(is_active=False)
    elif status_filter == "suspended":
        qs = qs.filter(is_suspended=True).filter(
            Q(suspended_until__isnull=True) | Q(suspended_until__gt=timezone.now())
        )
    else:
        status_filter = ""

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)

    return render(
        request,
        "dashboards/admin_users.html",
        {
            "active_nav": "dashboard",
            "active_dash": "users",
            "is_admin_shell": True,
            "page_obj": page_obj,
            "users_list": page_obj.object_list,
            "total_filtered": paginator.count,
            "summary_counts": summary_counts,
            "search_query": query,
            "role_filter": role_filter,
            "status_filter": status_filter,
            "role_choices": UserRole.choices,
            "pagination_query": params.urlencode(),
        },
    )


@role_required(UserRole.ADMIN)
def admin_user_detail(request, pk):
    """Allow administrators to inspect full account details and soft-ban status for a user."""
    UserModel = get_user_model()
    target_user = get_object_or_404(UserModel, pk=pk)
    target_user.check_and_lift_expired_suspension()

    suspension_initial = {}
    if target_user.is_currently_suspended:
        suspension_initial = {
            "suspended_until": timezone.localtime(target_user.suspended_until).strftime("%Y-%m-%dT%H:%M")
            if target_user.suspended_until
            else "",
            "suspension_reason": target_user.suspension_reason,
            "suspension_improvements": target_user.suspension_improvements,
        }

    context = {
        "active_nav": "dashboard",
        "active_dash": "users",
        "suspension_form": UserSuspensionForm(initial=suspension_initial),
        "can_suspend": not (
            target_user.pk == request.user.pk
            or target_user.is_superuser
            or target_user.role == UserRole.ADMIN
        ),
    }
    context.update(get_admin_user_detail_context(target_user))
    return render(request, "dashboards/admin_user_detail.html", context)


@role_required(UserRole.ADMIN)
@require_POST
def admin_user_suspend(request, pk):
    """Soft-ban (suspend) a user account with till date, reason, and future improvements."""
    UserModel = get_user_model()
    target_user = get_object_or_404(UserModel, pk=pk)

    if (
        target_user.pk == request.user.pk
        or target_user.is_superuser
        or target_user.role == UserRole.ADMIN
    ):
        messages.error(request, "Administrator accounts cannot be suspended.")
        return redirect("accounts:admin_user_detail", pk=target_user.pk)

    form = UserSuspensionForm(request.POST)
    if form.is_valid():
        target_user.suspend_account(
            admin_user=request.user,
            until_dt=form.cleaned_data["suspended_until"],
            reason=form.cleaned_data["suspension_reason"],
            improvements=form.cleaned_data["suspension_improvements"],
        )
        until_str = timezone.localtime(target_user.suspended_until).strftime("%b %d, %Y at %I:%M %p")
        messages.success(
            request,
            f"User '{target_user.display_name}' has been suspended until {until_str}.",
        )
        return redirect("accounts:admin_user_detail", pk=target_user.pk)

    messages.error(request, "Please provide a valid future date, suspension reason, and future improvements.")
    context = {
        "active_nav": "dashboard",
        "active_dash": "users",
        "suspension_form": form,
        "can_suspend": True,
    }
    context.update(get_admin_user_detail_context(target_user))
    return render(request, "dashboards/admin_user_detail.html", context)


@role_required(UserRole.ADMIN)
@require_POST
def admin_user_unsuspend(request, pk):
    """Lift an active soft ban / suspension on a user account."""
    UserModel = get_user_model()
    target_user = get_object_or_404(UserModel, pk=pk)
    target_user.lift_suspension()
    notify_user(
        target_user,
        title="Account suspension lifted",
        message="An administrator has lifted your account suspension. Full marketplace access is restored.",
        category=NotificationCategory.ACCOUNT,
        level=NotificationLevel.SUCCESS,
        target_url=reverse(target_user.get_dashboard_url_name()),
    )
    messages.success(request, f"Suspension lifted for '{target_user.display_name}'. User can sign in again.")
    return redirect("accounts:admin_user_detail", pk=target_user.pk)


@role_required(UserRole.ADMIN)
def admin_moderation_queue(request):
    return properties_admin_moderation_queue(request)


@role_required(UserRole.ADMIN)
@require_POST
def admin_report_update(request, pk):
    return properties_admin_report_update(request, pk)


@role_required(UserRole.ADMIN)
def admin_agent_verification(request):
    raise NotImplementedError("Agent verification queue is not implemented yet.")


@role_required(UserRole.BUYER)
def buyer_favorites(request):
    raise NotImplementedError("Saved favorites is not implemented yet.")


@role_required(UserRole.BUYER)
def buyer_inquiries(request):
    raise NotImplementedError("Buyer inquiries is not implemented yet.")


@role_required(UserRole.SELLER)
def seller_add_property(request):
    return properties_seller_add_property(request)


@role_required(UserRole.SELLER)
def seller_listings(request):
    return properties_seller_manage_properties(request)


@role_required(UserRole.SELLER)
def seller_edit_property(request, pk):
    return properties_seller_edit_property(request, pk)


@role_required(UserRole.SELLER)
def seller_toggle_status(request, pk):
    return properties_seller_toggle_status(request, pk)


@role_required(UserRole.SELLER)
def seller_delete_property(request, pk):
    return properties_seller_delete_property(request, pk)


@role_required(UserRole.SELLER)
def seller_inquiries(request):
    raise NotImplementedError("Inquiries received is not implemented yet.")


@role_required(UserRole.SELLER)
def seller_messages(request):
    return redirect("messaging:inbox")


@role_required(UserRole.AGENT)
def agent_listings(request):
    raise NotImplementedError("Agent authorized listings management is not implemented yet.")


@role_required(UserRole.AGENT)
def agent_verification(request):
    raise NotImplementedError("Agent verification is not implemented yet.")


@login_required
def profile_view(request):
    context = {"active_nav": "profile"}
    if request.user.role == UserRole.SELLER:
        context["seller_stats"] = get_seller_profile_stats(request.user)
        context["verification_summary"] = request.user.get_seller_verification_summary()
    return render(
        request,
        "accounts/profile.html",
        context,
    )


@role_required(UserRole.SELLER)
def seller_verify_profile(request):
    """Seller identity verification submission page with strict 3-attempt tracking."""
    summary = request.user.get_seller_verification_summary()
    form = None

    if request.method == "POST":
        if request.user.is_verified:
            messages.info(request, "Your seller profile is already verified.")
            return redirect("accounts:seller_verify_profile")
        if summary["is_pending"]:
            messages.warning(
                request,
                "You already have a verification request pending admin review.",
            )
            return redirect("accounts:seller_verify_profile")
        if summary["is_permanently_locked"]:
            messages.error(
                request,
                "You have used all 3 verification attempts. Verification is now permanently disabled.",
            )
            return redirect("accounts:seller_verify_profile")

        form = SellerVerificationRequestForm(
            request.POST,
            request.FILES,
            user=request.user,
        )
        if form.is_valid():
            with transaction.atomic():
                # Re-evaluate counts atomically inside transaction to guard against duplicate rapid POSTs
                current_pending = SellerVerificationRequest.objects.filter(
                    seller=request.user,
                    status=SellerVerificationStatus.PENDING,
                ).exists()
                rejected_count = SellerVerificationRequest.objects.filter(
                    seller=request.user,
                    status=SellerVerificationStatus.REJECTED,
                ).count()

                if current_pending:
                    messages.warning(
                        request,
                        "A pending verification request already exists for your account.",
                    )
                    return redirect("accounts:seller_verify_profile")
                if rejected_count >= SellerVerificationRequest.MAX_ATTEMPTS:
                    messages.error(
                        request,
                        "Maximum verification attempts reached.",
                    )
                    return redirect("accounts:seller_verify_profile")

                verification_req = form.save(commit=False)
                verification_req.seller = request.user
                verification_req.attempt_number = rejected_count + 1
                verification_req.status = SellerVerificationStatus.PENDING
                verification_req.save()

            notify_admins(
                title="New seller verification request",
                message=f"{request.user.display_name} submitted verification attempt #{verification_req.attempt_number} for review.",
                category=NotificationCategory.VERIFICATION,
                level=NotificationLevel.INFO,
                target_url=f"{reverse('accounts:admin_verification_requests')}?status=pending",
                exclude_user_id=request.user.pk,
            )

            messages.success(
                request,
                "Your verification request has been submitted and is now Pending admin review.",
            )
            return redirect("accounts:seller_verify_profile")

        messages.error(
            request,
            "Please fix the validation errors highlighted below before submitting.",
        )
    elif summary["can_submit"]:
        form = SellerVerificationRequestForm(user=request.user)

    if request.method == "GET":
        Notification.objects.filter(
            recipient=request.user,
            category=NotificationCategory.VERIFICATION,
            is_read=False,
        ).update(is_read=True, read_at=timezone.now())

    return render(
        request,
        "accounts/seller_verify_profile.html",
        {
            "form": form,
            "summary": summary,
            "active_nav": "verify_profile",
        },
    )


@role_required(UserRole.ADMIN)
def admin_verification_requests(request):
    """Admin queue for reviewing seller verification submissions and prior attempts."""
    status_filter = request.GET.get("status", "pending").strip().lower()
    search_query = request.GET.get("q", "").strip()

    all_requests = SellerVerificationRequest.objects.select_related(
        "seller", "reviewed_by"
    )
    counts = {
        "all": all_requests.count(),
        "pending": all_requests.filter(status=SellerVerificationStatus.PENDING).count(),
        "approved": all_requests.filter(status=SellerVerificationStatus.APPROVED).count(),
        "rejected": all_requests.filter(status=SellerVerificationStatus.REJECTED).count(),
    }

    qs = all_requests
    if status_filter in {
        SellerVerificationStatus.PENDING,
        SellerVerificationStatus.APPROVED,
        SellerVerificationStatus.REJECTED,
    }:
        qs = qs.filter(status=status_filter)
    else:
        status_filter = "all"

    if search_query:
        qs = qs.filter(
            Q(full_legal_name__icontains=search_query)
            | Q(seller__full_name__icontains=search_query)
            | Q(seller__email__icontains=search_query)
        )

    paginator = Paginator(qs.order_by("-created_at"), 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    seller_ids = {item.seller_id for item in page_obj.object_list}
    history_by_seller = {}
    if seller_ids:
        seller_history_qs = (
            SellerVerificationRequest.objects.filter(seller_id__in=seller_ids)
            .select_related("reviewed_by")
            .order_by("-created_at")
        )
        for hist in seller_history_qs:
            history_by_seller.setdefault(hist.seller_id, []).append(hist)

    for item in page_obj.object_list:
        all_seller_attempts = history_by_seller.get(item.seller_id, [])
        item.previous_attempts = [a for a in all_seller_attempts if a.pk != item.pk]
        item.rejected_count = sum(
            1 for a in all_seller_attempts if a.status == SellerVerificationStatus.REJECTED
        )
        item.max_attempts = SellerVerificationRequest.MAX_ATTEMPTS
        item.seller_status_label = item.seller.seller_verification_status_label
        item.decision_form = AdminVerificationDecisionForm()

    return render(
        request,
        "dashboards/admin_verification_requests.html",
        {
            "requests_page": page_obj,
            "status_filter": status_filter,
            "search_query": search_query,
            "counts": counts,
            "is_admin_shell": True,
            "active_nav": "verification_requests",
        },
    )


@role_required(UserRole.ADMIN)
@require_POST
def admin_verification_review(request, pk):
    """Approve or reject a pending seller verification request."""
    ver_req = get_object_or_404(
        SellerVerificationRequest.objects.select_related("seller"),
        pk=pk,
    )
    redirect_status = request.POST.get("next_status", "pending").strip() or "pending"
    redirect_url = f"{redirect('accounts:admin_verification_requests').url}?status={redirect_status}"

    if ver_req.status != SellerVerificationStatus.PENDING:
        messages.warning(
            request,
            f"Request #{ver_req.attempt_number} for {ver_req.seller.display_name} has already been reviewed.",
        )
        return redirect(redirect_url)

    form = AdminVerificationDecisionForm(request.POST)
    if not form.is_valid():
        error_msg = (
            form.errors.get("rejection_reason", [None])[0]
            or form.errors.get("decision", [None])[0]
            or "Invalid review submission."
        )
        messages.error(request, error_msg)
        return redirect(redirect_url)

    decision = form.cleaned_data["decision"]
    with transaction.atomic():
        ver_req.reviewed_by = request.user
        ver_req.reviewed_at = timezone.now()
        if decision == AdminVerificationDecisionForm.DECISION_APPROVE:
            ver_req.status = SellerVerificationStatus.APPROVED
            ver_req.rejection_reason = ""
            ver_req.save(
                update_fields=[
                    "status",
                    "rejection_reason",
                    "reviewed_by",
                    "reviewed_at",
                    "updated_at",
                ]
            )
            ver_req.seller.is_verified = True
            ver_req.seller.save(update_fields=["is_verified"])
            notify_user(
                ver_req.seller,
                title="Profile verification approved",
                message=(
                    f"Your seller profile verification (Attempt #{ver_req.attempt_number}) has been approved. "
                    "Your Verified badge is now active on your profile and listings."
                ),
                category=NotificationCategory.VERIFICATION,
                level=NotificationLevel.SUCCESS,
                target_url=reverse("accounts:seller_verify_profile"),
            )
            messages.success(
                request,
                f"Seller {ver_req.seller.display_name} has been approved and is now Verified.",
            )
        else:
            ver_req.status = SellerVerificationStatus.REJECTED
            ver_req.rejection_reason = form.cleaned_data["rejection_reason"]
            ver_req.save(
                update_fields=[
                    "status",
                    "rejection_reason",
                    "reviewed_by",
                    "reviewed_at",
                    "updated_at",
                ]
            )
            if ver_req.seller.is_verified:
                ver_req.seller.is_verified = False
                ver_req.seller.save(update_fields=["is_verified"])
            rejected_total = SellerVerificationRequest.objects.filter(
                seller=ver_req.seller,
                status=SellerVerificationStatus.REJECTED,
            ).count()
            remaining = max(0, SellerVerificationRequest.MAX_ATTEMPTS - rejected_total)
            if remaining > 0:
                attempt_note = f"You have {remaining} verification attempt{'s' if remaining != 1 else ''} remaining."
                notif_level = NotificationLevel.WARNING
            else:
                attempt_note = "You have used all 3 verification attempts. Verification is now permanently disabled."
                notif_level = NotificationLevel.ERROR
            notify_user(
                ver_req.seller,
                title="Profile verification rejected",
                message=(
                    f"Your verification request (Attempt #{ver_req.attempt_number}) was rejected. "
                    f"Reason: {ver_req.rejection_reason} {attempt_note}"
                ),
                category=NotificationCategory.VERIFICATION,
                level=notif_level,
                target_url=reverse("accounts:seller_verify_profile"),
            )
            messages.info(
                request,
                f"Verification request #{ver_req.attempt_number} for {ver_req.seller.display_name} was rejected.",
            )

    return redirect(redirect_url)


@login_required
def verification_document_view(request, pk, doc_field):
    """Serve uploaded verification documents exclusively to the owning seller or an Admin."""
    allowed_fields = {
        "id_document",
        "professional_certifications",
        "experience_certificates",
    }
    if doc_field not in allowed_fields:
        raise Http404("Unknown document type.")

    ver_req = get_object_or_404(
        SellerVerificationRequest.objects.select_related("seller"),
        pk=pk,
    )
    is_admin = request.user.role == UserRole.ADMIN or request.user.is_superuser
    is_owner = ver_req.seller_id == request.user.id
    if not (is_admin or is_owner):
        return HttpResponseForbidden(
            "You do not have permission to access this verification document."
        )

    file_field = getattr(ver_req, doc_field, None)
    if not file_field:
        raise Http404("Requested document was not uploaded.")

    try:
        file_handle = file_field.open("rb")
    except FileNotFoundError:
        raise Http404("Document file could not be found on server.")

    content_type, _ = mimetypes.guess_type(file_field.name)
    response = FileResponse(
        file_handle,
        as_attachment=False,
        filename=os.path.basename(file_field.name),
        content_type=content_type or "application/octet-stream",
    )
    response["Content-Disposition"] = f'inline; filename="{os.path.basename(file_field.name)}"'
    return response


@role_required(UserRole.SELLER)
def seller_profile_stats_api(request):
    """Return live DB counts of sold and rented properties for real-time profile updates."""
    return JsonResponse(get_seller_profile_stats(request.user))


def seller_public_profile_view(request, pk):
    """Allow buyers and visitors to view a seller's public details, track record, and active listings."""
    from properties.models import Property, PropertyStatus

    UserModel = get_user_model()
    seller = get_object_or_404(
        UserModel,
        pk=pk,
        role=UserRole.SELLER,
        is_active=True,
    )
    seller.check_and_lift_expired_suspension()
    if seller.is_currently_suspended:
        raise Http404("Seller profile is not available.")

    public_listings = list(
        Property.objects.filter(
            owner=seller,
            status=PropertyStatus.AVAILABLE,
            is_approved=True,
        )
        .prefetch_related("images")
        .order_by("-created_at")
    )

    return render(
        request,
        "accounts/seller_public_profile.html",
        {
            "seller": seller,
            "seller_stats": get_seller_profile_stats(seller),
            "verification_summary": seller.get_seller_verification_summary(),
            "public_listings": public_listings,
            "active_nav": "buy",
        },
    )


@login_required
def edit_profile_view(request):
    if request.method == "POST":
        form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated.")
            return redirect("accounts:profile")
        messages.error(request, "Please fix the errors below before saving.")
    else:
        form = ProfileUpdateForm(instance=request.user)

    return render(
        request,
        "accounts/edit_profile.html",
        {"form": form, "active_nav": "profile"},
    )


@login_required
def change_password_view(request):
    if request.method == "POST":
        form = CustomPasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been changed successfully.")
            return redirect("accounts:profile")
        messages.error(request, "Please correct the password errors below.")
    else:
        form = CustomPasswordChangeForm(user=request.user)

    return render(
        request,
        "accounts/change_password.html",
        {"form": form, "active_nav": "profile"},
    )


def _is_ajax_request(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


@login_required
def notifications_list(request):
    """Display full paginated notification history with category/unread filters."""
    filter_key = (request.GET.get("filter") or "all").strip().lower()
    base_qs = Notification.objects.filter(recipient=request.user)

    counts = {
        "all": base_qs.count(),
        "unread": base_qs.filter(is_read=False).count(),
        "verification": base_qs.filter(category=NotificationCategory.VERIFICATION).count(),
        "message": base_qs.filter(category=NotificationCategory.MESSAGE).count(),
        "inquiry": base_qs.filter(category=NotificationCategory.INQUIRY).count(),
        "report": base_qs.filter(category=NotificationCategory.REPORT).count(),
    }

    qs = base_qs
    valid_categories = {choice[0] for choice in NotificationCategory.choices}
    if filter_key == "unread":
        qs = qs.filter(is_read=False)
    elif filter_key in valid_categories:
        qs = qs.filter(category=filter_key)
    else:
        filter_key = "all"

    paginator = Paginator(qs.order_by("-created_at"), 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "accounts/notifications.html",
        {
            "notifications_page": page_obj,
            "filter_key": filter_key,
            "counts": counts,
            "active_nav": "notifications",
            "is_admin_shell": request.user.role == UserRole.ADMIN or request.user.is_superuser,
        },
    )


@login_required
def notifications_feed_api(request):
    """Return live unread count and latest notifications as JSON for polling/refresh."""
    qs = Notification.objects.filter(recipient=request.user)
    unread_count = qs.filter(is_read=False).count()
    items = [serialize_notification(n) for n in qs.order_by("-created_at")[:10]]
    return JsonResponse({"unread_count": unread_count, "notifications": items})


@login_required
@require_POST
def notification_mark_read(request, pk):
    """Mark a single notification belonging to the current user as read or unread."""
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    action = (request.POST.get("action") or "read").strip().lower()
    if action == "unread":
        notif.mark_unread()
    else:
        notif.mark_read()

    if _is_ajax_request(request):
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return JsonResponse(
            {
                "ok": True,
                "id": str(notif.pk),
                "is_read": notif.is_read,
                "unread_count": unread_count,
                "target_url": notif.target_url or "",
            }
        )

    next_url = request.POST.get("next", "").strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    if action == "read" and notif.target_url and notif.target_url.startswith("/"):
        return redirect(notif.target_url)
    return redirect("accounts:notifications_list")


@login_required
@require_POST
def notifications_mark_all_read(request):
    """Mark all unread notifications for the signed-in user as read."""
    now = timezone.now()
    Notification.objects.filter(recipient=request.user, is_read=False).update(
        is_read=True,
        read_at=now,
    )
    if _is_ajax_request(request):
        return JsonResponse({"ok": True, "unread_count": 0})
    messages.success(request, "All notifications marked as read.")
    next_url = request.POST.get("next", "").strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect("accounts:notifications_list")


@login_required
@require_POST
def notification_delete(request, pk):
    """Delete a single notification belonging strictly to the signed-in user."""
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notif.delete()
    if _is_ajax_request(request):
        unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()
        return JsonResponse({"ok": True, "id": str(pk), "unread_count": unread_count})
    messages.info(request, "Notification removed.")
    return redirect("accounts:notifications_list")


@login_required
@require_POST
def notifications_clear_read(request):
    """Remove all already-read notifications for the signed-in user."""
    deleted_count, _ = Notification.objects.filter(recipient=request.user, is_read=True).delete()
    if deleted_count:
        messages.info(request, f"Cleared {deleted_count} read notification{'s' if deleted_count != 1 else ''}.")
    else:
        messages.info(request, "No read notifications to clear.")
    return redirect("accounts:notifications_list")
