from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .decorators import role_required
from .forms import (
    CustomPasswordChangeForm,
    LoginForm,
    ProfileUpdateForm,
    RegistrationForm,
)
from .models import UserRole
from .services import (
    get_admin_dashboard_context,
    get_agent_dashboard_context,
    get_buyer_dashboard_context,
    get_seller_dashboard_context,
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
        messages.error(request, "Sign-in failed. Please check your credentials.")
    else:
        form = LoginForm(request=request)

    return render(
        request,
        "accounts/login.html",
        {"form": form, "next": next_url, "active_nav": "login"},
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
    raise NotImplementedError("Seller messages is not implemented yet.")


@role_required(UserRole.SELLER)
def seller_documents(request):
    raise NotImplementedError("Uploaded documents is not implemented yet.")


@role_required(UserRole.AGENT)
def agent_listings(request):
    raise NotImplementedError("Agent authorized listings management is not implemented yet.")


@role_required(UserRole.AGENT)
def agent_verification(request):
    raise NotImplementedError("Agent verification is not implemented yet.")


@login_required
def profile_view(request):
    return render(
        request,
        "accounts/profile.html",
        {"active_nav": "profile"},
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
