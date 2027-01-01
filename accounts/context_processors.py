from .models import Notification


def notifications_context(request):
    """Provide unread notification count for signed-in users across templates."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {
            "unread_notifications_count": 0,
        }

    return {
        "unread_notifications_count": Notification.objects.filter(
            recipient=user,
            is_read=False,
        ).count(),
    }
