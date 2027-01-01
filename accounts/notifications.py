from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db.models import Q
from django.utils import timezone
from django.utils.timesince import timesince

from .models import (
    Notification,
    NotificationCategory,
    NotificationLevel,
    User,
    UserRole,
)


def notification_group_name(user_id):
    return f"user_notifications_{user_id}"


def serialize_notification(notif):
    """Serialize a Notification model instance for JSON/WebSocket delivery."""
    local_dt = timezone.localtime(notif.created_at)
    return {
        "id": str(notif.pk),
        "category": notif.category,
        "category_label": notif.get_category_display(),
        "level": notif.level,
        "title": notif.title,
        "message": notif.message,
        "target_url": notif.target_url or "",
        "is_read": bool(notif.is_read),
        "time_ago": f"{timesince(notif.created_at)} ago",
        "created_at_iso": local_dt.isoformat(),
        "created_at_display": local_dt.strftime("%b %d, %Y %I:%M %p"),
    }


def _broadcast_notification(notif):
    try:
        channel_layer = get_channel_layer()
        if channel_layer is not None:
            unread_count = Notification.objects.filter(
                recipient_id=notif.recipient_id,
                is_read=False,
            ).count()
            async_to_sync(channel_layer.group_send)(
                notification_group_name(notif.recipient_id),
                {
                    "type": "push_notification",
                    "notification": serialize_notification(notif),
                    "unread_count": unread_count,
                },
            )
    except Exception:
        # Realtime push must never fail a database transaction under WSGI/tests.
        pass


def notify_user(
    recipient,
    *,
    title,
    message,
    category=NotificationCategory.SYSTEM,
    level=NotificationLevel.INFO,
    target_url="",
):
    """Persist an in-web notification for a single active user and push over Channels."""
    if recipient is None or not getattr(recipient, "pk", None):
        return None
    if not getattr(recipient, "is_active", True):
        return None

    notif = Notification.objects.create(
        recipient=recipient,
        category=category,
        level=level,
        title=(title or "")[:160],
        message=message or "",
        target_url=(target_url or "")[:300],
    )
    _broadcast_notification(notif)
    return notif


def notify_admins(
    *,
    title,
    message,
    category=NotificationCategory.SYSTEM,
    level=NotificationLevel.INFO,
    target_url="",
    exclude_user_id=None,
):
    """Broadcast a persistent in-web notification to all active Administrators."""
    admins_qs = User.objects.filter(
        Q(role=UserRole.ADMIN) | Q(is_superuser=True),
        is_active=True,
    ).distinct()
    if exclude_user_id is not None:
        admins_qs = admins_qs.exclude(pk=exclude_user_id)

    created = []
    for admin_user in admins_qs:
        notif = notify_user(
            admin_user,
            title=title,
            message=message,
            category=category,
            level=level,
            target_url=target_url,
        )
        if notif is not None:
            created.append(notif)
    return created
