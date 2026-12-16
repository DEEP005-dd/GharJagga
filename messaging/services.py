import os
import re

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

MAX_MESSAGE_LENGTH = 2000
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".webm"}
DOC_EXTENSIONS = {".pdf"}
ALLOWED_ATTACHMENT_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | DOC_EXTENSIONS

URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_links(text):
    """Return unique HTTP(S) URLs found in a message body."""
    if not text:
        return []
    seen = []
    for raw in URL_PATTERN.findall(text):
        cleaned = raw.rstrip(".,;:!?)")
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


def detect_attachment_kind(filename):
    ext = os.path.splitext((filename or "").lower())[1]
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return "file"


def validate_attachment(uploaded_file):
    """Validate uploaded chat attachment extension and size."""
    if uploaded_file is None:
        return None
    ext = os.path.splitext((uploaded_file.name or "").lower())[1]
    if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
        return (
            f"Unsupported attachment format '{ext or 'unknown'}'. "
            "Allowed formats: JPG, PNG, WEBP, GIF, MP4, WEBM, or PDF."
        )
    if uploaded_file.size > MAX_ATTACHMENT_BYTES:
        return f"Attachment '{uploaded_file.name}' exceeds the 10 MB limit."
    return None


def serialize_message(msg):
    """Serialize a Message ORM instance for JSON/WebSocket transport."""
    local_dt = timezone.localtime(msg.created_at)
    return {
        "message_id": msg.pk,
        "room_id": msg.room_id,
        "sender_id": msg.sender_id,
        "sender_name": msg.sender.display_name,
        "sender_initials": msg.sender.initials,
        "content": msg.content or "",
        "attachment_url": msg.attachment_url,
        "attachment_name": msg.attachment_name or "",
        "attachment_kind": msg.attachment_kind or "",
        "is_pinned": bool(msg.is_pinned),
        "links": extract_links(msg.content),
        "timestamp_iso": local_dt.isoformat(),
        "timestamp_display": local_dt.strftime("%b %d, %Y • %I:%M %p").lstrip("0"),
    }


def broadcast_room_event(room_id, event_payload):
    """Broadcast a JSON event to all connected clients in the private room group."""
    channel_layer = get_channel_layer()
    if channel_layer is not None:
        async_to_sync(channel_layer.group_send)(f"chat_room_{room_id}", event_payload)
