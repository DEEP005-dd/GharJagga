from django.conf import settings
from django.db import models


class ChatRoom(models.Model):
    """Private 1-to-1 conversation room scoped to a property listing."""

    property = models.ForeignKey(
        "properties.Property",
        on_delete=models.CASCADE,
        related_name="chat_rooms",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="buyer_chat_rooms",
    )
    seller_or_agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="seller_chat_rooms",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("property", "buyer", "seller_or_agent")
        ordering = ["-updated_at"]

    def __str__(self):
        return f"ChatRoom #{self.pk}: {self.property.title} ({self.buyer} <-> {self.seller_or_agent})"

    def is_participant(self, user):
        if not user or not user.is_authenticated:
            return False
        return user.pk in (self.buyer_id, self.seller_or_agent_id)

    def other_participant(self, user):
        if user and user.pk == self.buyer_id:
            return self.seller_or_agent
        return self.buyer


class Message(models.Model):
    """Persisted message inside a private ChatRoom."""

    room = models.ForeignKey(
        ChatRoom,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_messages",
    )
    content = models.TextField(max_length=2000)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Message #{self.pk} in Room #{self.room_id} by {self.sender}"
