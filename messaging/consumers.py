import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.db import transaction
from django.db.models import Q
from django.urls import reverse

from accounts.models import NotificationCategory, NotificationLevel
from accounts.notifications import notify_user
from .models import ChatRoom, Message
from .services import MAX_MESSAGE_LENGTH, serialize_message


class PrivateChatConsumer(AsyncWebsocketConsumer):
    """Authenticated WebSocket consumer enforcing room membership and message validation."""

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        raw_room_id = self.scope.get("url_route", {}).get("kwargs", {}).get("room_id")
        try:
            self.room_id = int(raw_room_id)
        except (TypeError, ValueError):
            await self.close(code=4400)
            return

        self.user_id = user.pk
        is_member = await self._is_room_member(self.room_id, self.user_id)
        if not is_member:
            await self.close(code=4403)
            return

        self.room_group_name = f"chat_room_{self.room_id}"
        if self.channel_layer is not None:
            await self.channel_layer.group_add(self.room_group_name, self.channel_name)

        await self.accept()

    async def disconnect(self, close_code):
        if getattr(self, "room_group_name", None) and self.channel_layer is not None:
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        if not text_data:
            await self._send_error("Invalid empty frame.")
            return

        try:
            payload = json.loads(text_data)
        except (json.JSONDecodeError, TypeError):
            await self._send_error("Invalid JSON payload.")
            return

        if not isinstance(payload, dict):
            await self._send_error("Message payload must be a JSON object.")
            return

        raw_message = payload.get("message")
        if not isinstance(raw_message, str):
            await self._send_error("Message text is required.")
            return

        content = raw_message.strip()
        if not content:
            await self._send_error("Message cannot be blank.")
            return

        if len(content) > MAX_MESSAGE_LENGTH:
            await self._send_error(
                f"Message exceeds the {MAX_MESSAGE_LENGTH}-character limit."
            )
            return

        saved = await self._create_message_if_member(self.room_id, self.user_id, content)
        if saved is None:
            await self._send_error("You are not authorized to post in this conversation.")
            await self.close(code=4403)
            return

        if self.channel_layer is not None:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "chat_message",
                    **saved,
                },
            )

    async def chat_message(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "chat_message",
                    "message_id": event["message_id"],
                    "room_id": event["room_id"],
                    "sender_id": event["sender_id"],
                    "sender_name": event["sender_name"],
                    "sender_initials": event["sender_initials"],
                    "content": event["content"],
                    "attachment_url": event.get("attachment_url", ""),
                    "attachment_name": event.get("attachment_name", ""),
                    "attachment_kind": event.get("attachment_kind", ""),
                    "is_pinned": bool(event.get("is_pinned", False)),
                    "links": event.get("links", []),
                    "timestamp_iso": event["timestamp_iso"],
                    "timestamp_display": event["timestamp_display"],
                    "is_mine": event["sender_id"] == getattr(self, "user_id", None),
                }
            )
        )

    async def chat_pin_update(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "pin_update",
                    "message_id": event["message_id"],
                    "is_pinned": bool(event["is_pinned"]),
                }
            )
        )

    async def _send_error(self, message):
        await self.send(text_data=json.dumps({"type": "error", "error": message}))

    @database_sync_to_async
    def _is_room_member(self, room_id, user_id):
        return (
            ChatRoom.objects.filter(pk=room_id)
            .filter(Q(buyer_id=user_id) | Q(seller_or_agent_id=user_id))
            .exists()
        )

    @database_sync_to_async
    def _create_message_if_member(self, room_id, user_id, content):
        with transaction.atomic():
            room = (
                ChatRoom.objects.select_related("buyer", "seller_or_agent")
                .filter(pk=room_id)
                .filter(Q(buyer_id=user_id) | Q(seller_or_agent_id=user_id))
                .first()
            )
            if room is None:
                return None

            sender = room.buyer if room.buyer_id == user_id else room.seller_or_agent
            msg = Message.objects.create(
                room=room,
                sender=sender,
                content=content,
            )
            room.save(update_fields=["updated_at"])
            recipient = room.seller_or_agent if sender.pk == room.buyer_id else room.buyer
            preview = (content[:90] + "...") if len(content) > 90 else content
            notify_user(
                recipient,
                title=f"New message from {sender.display_name}",
                message=preview,
                category=NotificationCategory.MESSAGE,
                level=NotificationLevel.INFO,
                target_url=reverse("messaging:room", args=[room.pk]),
            )
            return serialize_message(msg)
