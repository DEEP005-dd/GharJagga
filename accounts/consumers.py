import json

from channels.generic.websocket import AsyncWebsocketConsumer

from .notifications import notification_group_name


class NotificationConsumer(AsyncWebsocketConsumer):
    """Authenticated WebSocket consumer pushing live in-web notifications per user."""

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        self.user_id = user.pk
        self.group_name = notification_group_name(self.user_id)
        if self.channel_layer is not None:
            await self.channel_layer.group_add(self.group_name, self.channel_name)

        await self.accept()

    async def disconnect(self, close_code):
        if getattr(self, "group_name", None) and self.channel_layer is not None:
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def push_notification(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "notification",
                    "notification": event["notification"],
                    "unread_count": event.get("unread_count", 0),
                }
            )
        )
