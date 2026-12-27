from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

User = get_user_model()


class EmailOrUsernameBackend(ModelBackend):
    """Authenticate using either email address or username (case-insensitive)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = (username or kwargs.get(User.USERNAME_FIELD) or "").strip()
        if not identifier or not password:
            return None

        user = (
            User.objects.filter(
                Q(email__iexact=identifier) | Q(username__iexact=identifier)
            )
            .order_by("id")
            .first()
        )
        if not user or not user.check_password(password) or not self.user_can_authenticate(user):
            return None

        if hasattr(user, "check_and_lift_expired_suspension"):
            user.check_and_lift_expired_suspension()
        if getattr(user, "is_currently_suspended", False):
            return None
        return user
