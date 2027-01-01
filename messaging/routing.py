from django.urls import re_path

from accounts import consumers as account_consumers
from . import consumers

websocket_urlpatterns = [
    re_path(r"^ws/chat/(?P<room_id>\d+)/$", consumers.PrivateChatConsumer.as_asgi()),
    re_path(r"^ws/notifications/$", account_consumers.NotificationConsumer.as_asgi()),
]
