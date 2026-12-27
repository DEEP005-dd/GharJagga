from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect


class SuspendedUserMiddleware:
    """Immediately sign out any active session whose user account has been suspended."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user and user.is_authenticated and hasattr(user, "check_and_lift_expired_suspension"):
            user.check_and_lift_expired_suspension()
            if user.is_currently_suspended:
                info = user.get_suspension_context()
                logout(request)
                request.session["suspension_info"] = info
                messages.error(
                    request,
                    f"Sign-in stopped: your account is suspended until {info['until_display']}.",
                )
                return redirect("accounts:login")
        return self.get_response(request)
