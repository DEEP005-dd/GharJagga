from functools import wraps
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from .models import UserRole


def _user_has_role(user, allowed_roles):
    if not user.is_authenticated:
        return False
    if user.is_superuser and UserRole.ADMIN in allowed_roles:
        return True
    return user.role in allowed_roles


def role_required(*allowed_roles):
    """Server-side decorator enforcing authentication and role membership."""

    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not _user_has_role(request.user, allowed_roles):
                raise PermissionDenied("You do not have permission to access this dashboard.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Class-based view mixin enforcing server-side role authorization."""

    allowed_roles = ()
    raise_exception = True

    def test_func(self):
        return _user_has_role(self.request.user, self.allowed_roles)
