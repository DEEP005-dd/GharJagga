from django.contrib import admin

from .models import ChatRoom, Message


@admin.register(ChatRoom)
class ChatRoomAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "buyer", "seller_or_agent", "updated_at")
    search_fields = ("property__title", "buyer__email", "seller_or_agent__email")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "room", "sender", "is_read", "created_at")
    list_filter = ("is_read",)
    search_fields = ("content", "sender__email")
