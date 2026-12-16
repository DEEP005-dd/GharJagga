from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from properties.models import Property

from .forms import ChatMessageForm
from .models import ChatRoom, Message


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
            "other_user": None,
            "message_form": ChatMessageForm(),
            "active_nav": "dashboard",
            "active_dash": "messages",
        },
    )


@login_required
def room_view(request, room_id):
    """Display a private conversation thread and handle HTTP fallback sends."""
    room = _get_authorized_room(request.user, room_id)

    if request.method == "POST":
        form = ChatMessageForm(request.POST)
        if form.is_valid():
            Message.objects.create(
                room=room,
                sender=request.user,
                content=form.cleaned_data["message"],
            )
            room.save(update_fields=["updated_at"])
            return redirect("messaging:room", room_id=room.pk)
        messages.error(request, "Please enter a valid message (1 to 2000 characters).")
    else:
        form = ChatMessageForm()

    # Mark incoming messages from the counterparty as read
    Message.objects.filter(room=room, is_read=False).exclude(sender=request.user).update(
        is_read=True
    )

    rooms = _get_user_chat_rooms(request.user)
    chat_messages = list(room.messages.select_related("sender").order_by("created_at"))
    other_user = room.other_participant(request.user)

    return render(
        request,
        "messaging/chat.html",
        {
            "rooms": rooms,
            "active_room": room,
            "chat_messages": chat_messages,
            "other_user": other_user,
            "message_form": form,
            "active_nav": "dashboard",
            "active_dash": "messages",
        },
    )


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
