from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import (
    CustomPasswordChangeForm,
    LoginForm,
    ProfileUpdateForm,
    RegistrationForm,
    UserSuspensionForm,
)
from .models import UserRole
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
    return render(
        request,
        "accounts/profile.html",
        context,
    )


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
