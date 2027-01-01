from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Notification, NotificationCategory, NotificationLevel
from accounts.notifications import notify_user
from properties.models import Property

from .forms import ChatMessageForm
from .models import ChatRoom, Message
from .services import (
    MAX_MESSAGE_LENGTH,
    broadcast_room_event,
    detect_attachment_kind,
    extract_links,
    serialize_message,
    validate_attachment,
)


def _get_user_chat_rooms(user):
    """Return all private chat rooms belonging to the user with metadata."""
    rooms = list(
        ChatRoom.objects.filter(Q(buyer=user) | Q(seller_or_agent=user))
        .select_related("property", "buyer", "seller_or_agent")
        .prefetch_related("property__images", "messages")
        .order_by("-updated_at")
    )
    for room in rooms:
        room.other_user = room.other_participant(user)
        room_msgs = list(room.messages.all())
        room.last_message = room_msgs[-1] if room_msgs else None
        room.unread_count = sum(
            1 for m in room_msgs if not m.is_read and m.sender_id != user.pk
        )
    return rooms


def _get_authorized_room(user, room_id):
    """Fetch a ChatRoom and strictly enforce participant membership."""
    room = get_object_or_404(
        ChatRoom.objects.select_related("property", "buyer", "seller_or_agent").prefetch_related(
            "property__images"
        ),
        pk=room_id,
    )
    if not room.is_participant(user):
        raise PermissionDenied("You do not have permission to access this conversation.")
    return room


def _is_ajax(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


@login_required
def inbox_view(request):
    """Display the authenticated user's private conversations inbox."""
    rooms = _get_user_chat_rooms(request.user)
    return render(
        request,
        "messaging/chat.html",
        {
            "rooms": rooms,
            "active_room": None,
            "chat_messages": [],
            "media_messages": [],
            "link_items": [],
            "pinned_messages": [],
            "other_user": None,
            "message_form": ChatMessageForm(),
            "active_nav": "dashboard",
            "active_dash": "messages",
        },
    )


@login_required
def room_view(request, room_id):
    """Display a private conversation thread and handle text/media message sends."""
    room = _get_authorized_room(request.user, room_id)

    if request.method == "POST":
        raw_text = (request.POST.get("message") or "").strip()
        uploaded = request.FILES.get("attachment")
        error_msg = None

        if len(raw_text) > MAX_MESSAGE_LENGTH:
            error_msg = f"Message cannot exceed {MAX_MESSAGE_LENGTH} characters."
        elif uploaded is not None:
            error_msg = validate_attachment(uploaded)
        elif not raw_text:
            error_msg = "Please enter a message or attach a media file."

        if error_msg:
            if _is_ajax(request):
                return JsonResponse({"ok": False, "error": error_msg}, status=400)
            messages.error(request, error_msg)
        else:
            msg = Message.objects.create(
                room=room,
                sender=request.user,
                content=raw_text,
                attachment=uploaded if uploaded is not None else None,
                attachment_name=uploaded.name if uploaded is not None else "",
                attachment_kind=detect_attachment_kind(uploaded.name) if uploaded is not None else "",
            )
            room.save(update_fields=["updated_at"])
            serialized = serialize_message(msg)
            broadcast_room_event(room.pk, {"type": "chat_message", **serialized})

            recipient = room.other_participant(request.user)
            preview = (raw_text[:90] + "...") if len(raw_text) > 90 else raw_text
            if not preview and uploaded is not None:
                preview = f"Sent an attachment: {uploaded.name}"
            notify_user(
                recipient,
                title=f"New message from {request.user.display_name}",
                message=preview or "Sent you a new private message.",
                category=NotificationCategory.MESSAGE,
                level=NotificationLevel.INFO,
                target_url=reverse("messaging:room", args=[room.pk]),
            )

            if _is_ajax(request):
                return JsonResponse({"ok": True, "message": serialized})
            return redirect("messaging:room", room_id=room.pk)
    else:
        form = ChatMessageForm()

    if request.method == "POST":
        form = ChatMessageForm(request.POST)

    # Mark incoming messages from the counterparty as read
    Message.objects.filter(room=room, is_read=False).exclude(sender=request.user).update(
        is_read=True
    )
    Notification.objects.filter(
        recipient=request.user,
        category=NotificationCategory.MESSAGE,
        target_url=reverse("messaging:room", args=[room.pk]),
        is_read=False,
    ).update(is_read=True, read_at=timezone.now())

    rooms = _get_user_chat_rooms(request.user)
    chat_messages = list(
        room.messages.select_related("sender", "pinned_by").order_by("created_at")
    )
    media_messages = [m for m in chat_messages if m.attachment]
    link_items = [
        {"url": url, "message": m}
        for m in chat_messages
        for url in extract_links(m.content)
    ]
    pinned_messages = [m for m in chat_messages if m.is_pinned]
    other_user = room.other_participant(request.user)

    return render(
        request,
        "messaging/chat.html",
        {
            "rooms": rooms,
            "active_room": room,
            "chat_messages": chat_messages,
            "media_messages": media_messages,
            "link_items": link_items,
            "pinned_messages": pinned_messages,
            "other_user": other_user,
            "message_form": form,
            "active_nav": "dashboard",
            "active_dash": "messages",
        },
    )


@login_required
def attachment_view(request, message_id):
    """Serve private chat media attachments only to authorized room participants."""
    msg = get_object_or_404(Message.objects.select_related("room"), pk=message_id)
    if not msg.room.is_participant(request.user):
        raise PermissionDenied("You do not have permission to access this attachment.")
    if not msg.attachment:
        raise Http404("Attachment not found.")

    return FileResponse(
        msg.attachment.open("rb"),
        as_attachment=(msg.attachment_kind == "file"),
        filename=msg.attachment_name or "attachment",
    )


@login_required
@require_POST
def toggle_pin_view(request, message_id):
    """Pin or unpin a message inside a private conversation."""
    msg = get_object_or_404(Message.objects.select_related("room"), pk=message_id)
    if not msg.room.is_participant(request.user):
        raise PermissionDenied("You do not have permission to modify this conversation.")

    msg.is_pinned = not msg.is_pinned
    msg.pinned_by = request.user if msg.is_pinned else None
    msg.save(update_fields=["is_pinned", "pinned_by"])

    broadcast_room_event(
        msg.room_id,
        {
            "type": "chat_pin_update",
            "message_id": msg.pk,
            "is_pinned": msg.is_pinned,
        },
    )

    if _is_ajax(request):
        return JsonResponse({"ok": True, "message_id": msg.pk, "is_pinned": msg.is_pinned})
    return redirect("messaging:room", room_id=msg.room_id)


@login_required
@require_POST
def start_chat_view(request, property_id):
    """Open or reuse a private conversation between the signed-in user and property owner/agent."""
    prop = get_object_or_404(Property.objects.select_related("owner", "agent"), pk=property_id)
    if not prop.is_public:
        raise Http404("Property listing is not publicly available.")

    recipient = prop.agent or prop.owner
    if recipient.pk == request.user.pk:
        messages.info(request, "You cannot start a private chat with yourself on your own listing.")
        return redirect("properties:detail", pk=prop.pk)

    room, _created = ChatRoom.objects.get_or_create(
        property=prop,
        buyer=request.user,
        seller_or_agent=recipient,
    )
    return redirect("messaging:room", room_id=room.pk)
