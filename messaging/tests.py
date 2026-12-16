import io
import tempfile

from asgiref.sync import async_to_sync
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import UserRole
from accounts.services import get_buyer_dashboard_context, get_seller_dashboard_context
from properties.models import ListingType, Property, PropertyCategory, PropertyStatus

from .models import ChatRoom, Message
from .routing import websocket_urlpatterns

User = get_user_model()
TEMP_MEDIA = tempfile.mkdtemp()


def _make_chat_image(name="floorplan.png"):
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), color=(143, 45, 6)).save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


class _InjectUserMiddleware:
    """Test ASGI middleware wrapper to attach scope['user'] cleanly."""

    def __init__(self, inner, user):
        self.inner = inner
        self.user = user

    async def __call__(self, scope, receive, send):
        scope = dict(scope)
        scope["user"] = self.user
        return await self.inner(scope, receive, send)


def _ws_app_for(user):
    return _InjectUserMiddleware(URLRouter(websocket_urlpatterns), user)


class PrivateChatTests(TransactionTestCase):
    """Verify private chat permissions, WebSocket real-time delivery, validation, and DB persistence."""

    def setUp(self):
        self.password = "StrongPass!2026"
        self.seller = User.objects.create_user(
            email="chat_seller@gharjagga.test",
            full_name="Chat Seller",
            phone_number="9800000101",
            role=UserRole.SELLER,
            terms_accepted=True,
            password=self.password,
        )
        self.buyer = User.objects.create_user(
            email="chat_buyer@gharjagga.test",
            full_name="Chat Buyer",
            phone_number="9800000102",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.outsider = User.objects.create_user(
            email="chat_outsider@gharjagga.test",
            full_name="Outsider User",
            phone_number="9800000103",
            role=UserRole.BUYER,
            terms_accepted=True,
            password=self.password,
        )
        self.property = Property.objects.create(
            owner=self.seller,
            title="Bakhundole Residence",
            description="Peaceful residential house.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=42000000,
            land_area="5 Aana",
            city="Lalitpur",
            pinned_location="Bakhundole, Lalitpur",
            latitude="27.680000",
            longitude="85.314000",
            status=PropertyStatus.AVAILABLE,
            is_approved=True,
        )
        self.private_property = Property.objects.create(
            owner=self.seller,
            title="Private Hidden Listing",
            description="Not public.",
            listing_type=ListingType.SALE,
            category=PropertyCategory.HOUSES,
            price=25000000,
            land_area="4 Aana",
            city="Kathmandu",
            pinned_location="Baneshwor, Kathmandu",
            latitude="27.691500",
            longitude="85.342000",
            status=PropertyStatus.AVAILABLE,
            is_approved=False,
        )

    def test_start_chat_inbox_and_http_access_control(self):
        start_url = reverse("messaging:start", kwargs={"property_id": self.property.pk})
        inbox_url = reverse("messaging:inbox")

        # Anonymous requests require authentication
        self.assertEqual(self.client.get(inbox_url).status_code, 302)
        self.assertEqual(self.client.post(start_url).status_code, 302)

        # Cannot start chat on unapproved/private property
        self.client.force_login(self.buyer)
        private_start = reverse("messaging:start", kwargs={"property_id": self.private_property.pk})
        self.assertEqual(self.client.post(private_start).status_code, 404)

        # Seller cannot start chat with themselves on their own listing
        self.client.force_login(self.seller)
        self_start = self.client.post(start_url)
        self.assertRedirects(
            self_start, reverse("properties:detail", kwargs={"pk": self.property.pk})
        )
        self.assertEqual(ChatRoom.objects.count(), 0)

        # Buyer starts a private room with Seller and reusing returns same room
        self.client.force_login(self.buyer)
        res1 = self.client.post(start_url)
        room = ChatRoom.objects.get(property=self.property, buyer=self.buyer, seller_or_agent=self.seller)
        room_url = reverse("messaging:room", kwargs={"room_id": room.pk})
        self.assertRedirects(res1, room_url)

        res2 = self.client.post(start_url)
        self.assertRedirects(res2, room_url)
        self.assertEqual(ChatRoom.objects.count(), 1)

        # Outsider is forbidden (403) from viewing or posting to another user's private room
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(room_url).status_code, 403)
        self.assertEqual(self.client.post(room_url, {"message": "Snooping"}).status_code, 403)
        outsider_inbox = self.client.get(inbox_url)
        self.assertEqual(outsider_inbox.status_code, 200)
        self.assertNotContains(outsider_inbox, "Bakhundole Residence")

    def test_websocket_auth_membership_validation_and_realtime_delivery(self):
        room = ChatRoom.objects.create(
            property=self.property,
            buyer=self.buyer,
            seller_or_agent=self.seller,
        )
        ws_path = f"/ws/chat/{room.pk}/"

        async def run_ws_scenario():
            # 1. Anonymous user rejected
            anon_comm = WebsocketCommunicator(_ws_app_for(AnonymousUser()), ws_path)
            anon_connected, anon_code = await anon_comm.connect()
            self.assertFalse(anon_connected)
            self.assertEqual(anon_code, 4401)

            # 2. Authenticated non-member rejected
            outsider_comm = WebsocketCommunicator(_ws_app_for(self.outsider), ws_path)
            out_connected, out_code = await outsider_comm.connect()
            self.assertFalse(out_connected)
            self.assertEqual(out_code, 4403)

            # 3. Both Buyer and Seller connect cleanly
            buyer_comm = WebsocketCommunicator(_ws_app_for(self.buyer), ws_path)
            seller_comm = WebsocketCommunicator(_ws_app_for(self.seller), ws_path)
            b_ok, _ = await buyer_comm.connect()
            s_ok, _ = await seller_comm.connect()
            self.assertTrue(b_ok)
            self.assertTrue(s_ok)

            # 4. Invalid message payloads are rejected with error and never stored/broadcast
            await buyer_comm.send_to(text_data="not-json")
            err1 = await buyer_comm.receive_json_from()
            self.assertEqual(err1["type"], "error")

            await buyer_comm.send_json_to({"message": "   "})
            err2 = await buyer_comm.receive_json_from()
            self.assertEqual(err2["type"], "error")

            await buyer_comm.send_json_to({"message": "x" * 2001})
            err3 = await buyer_comm.receive_json_from()
            self.assertEqual(err3["type"], "error")

            self.assertTrue(await seller_comm.receive_nothing())

            # 5. Valid message is saved and delivered in real time with ownership & timestamp
            await buyer_comm.send_json_to({"message": "Is this house available for viewing tomorrow?"})
            buyer_frame = await buyer_comm.receive_json_from()
            seller_frame = await seller_comm.receive_json_from()

            self.assertEqual(buyer_frame["type"], "chat_message")
            self.assertEqual(buyer_frame["content"], "Is this house available for viewing tomorrow?")
            self.assertTrue(buyer_frame["is_mine"])
            self.assertTrue(bool(buyer_frame["timestamp_display"]))
            self.assertTrue(bool(buyer_frame["timestamp_iso"]))

            self.assertEqual(seller_frame["content"], "Is this house available for viewing tomorrow?")
            self.assertFalse(seller_frame["is_mine"])
            self.assertEqual(seller_frame["sender_name"], "Chat Buyer")

            await buyer_comm.disconnect()
            await seller_comm.disconnect()

        async_to_sync(run_ws_scenario)()

        # Verify database persistence and dashboard unread counts
        self.assertEqual(Message.objects.filter(room=room).count(), 1)
        buyer_ctx = get_buyer_dashboard_context(self.buyer)
        seller_ctx = get_seller_dashboard_context(self.seller)
        self.assertEqual(dict((c["label"], c["value"]) for c in buyer_ctx["summary_cards"])["Unread Messages"], 0)
        self.assertEqual(seller_ctx["messages_count"], 1)

        # Seller opens conversation -> history shows message, timestamp, and marks it read
        self.client.force_login(self.seller)
        room_res = self.client.get(reverse("messaging:room", kwargs={"room_id": room.pk}))
        self.assertEqual(room_res.status_code, 200)
        self.assertContains(room_res, "Is this house available for viewing tomorrow?")
        self.assertContains(room_res, "Chat Buyer")
        self.assertContains(room_res, "chat-bubble-row is-theirs")

        self.assertFalse(Message.objects.filter(room=room, is_read=False).exists())

    @override_settings(MEDIA_ROOT=TEMP_MEDIA)
    def test_media_attachments_links_tab_and_pinning_with_access_control(self):
        room = ChatRoom.objects.create(
            property=self.property,
            buyer=self.buyer,
            seller_or_agent=self.seller,
        )
        room_url = reverse("messaging:room", kwargs={"room_id": room.pk})

        self.client.force_login(self.buyer)

        # Invalid attachment format rejected
        bad_res = self.client.post(
            room_url,
            {"attachment": SimpleUploadedFile("bad.exe", b"MZ", content_type="application/octet-stream")},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(bad_res.status_code, 400)
        self.assertEqual(Message.objects.filter(room=room).count(), 0)

        # Upload valid image attachment with URL in caption
        img_res = self.client.post(
            room_url,
            {
                "message": "Check this floor plan and map https://gharjagga.com.np/floorplan",
                "attachment": _make_chat_image("floorplan.png"),
            },
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(img_res.status_code, 200)
        msg = Message.objects.get(room=room)
        self.assertEqual(msg.attachment_kind, "image")
        self.assertEqual(msg.attachment_name, "floorplan.png")

        # Protected attachment route allows participants, blocks outsiders (403)
        att_url = reverse("messaging:attachment", kwargs={"message_id": msg.pk})
        buyer_att = self.client.get(att_url)
        self.assertEqual(buyer_att.status_code, 200)
        buyer_att.close()

        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(att_url).status_code, 403)

        # Outsider cannot pin messages in someone else's room
        pin_url = reverse("messaging:toggle_pin", kwargs={"message_id": msg.pk})
        self.assertEqual(self.client.post(pin_url).status_code, 403)

        # Seller pins the message -> appears in Media, Links, and Pinned tabs
        self.client.force_login(self.seller)
        pin_res = self.client.post(pin_url)
        self.assertRedirects(pin_res, room_url)
        msg.refresh_from_db()
        self.assertTrue(msg.is_pinned)
        self.assertEqual(msg.pinned_by, self.seller)

        view_res = self.client.get(room_url)
        self.assertContains(view_res, 'data-tab="chat"')
        self.assertContains(view_res, 'data-tab="media"')
        self.assertContains(view_res, 'data-tab="links"')
        self.assertContains(view_res, 'data-tab="pinned"')
        self.assertContains(view_res, "https://gharjagga.com.np/floorplan")
        self.assertContains(view_res, f'data-pinned-id="{msg.pk}"')
        self.assertContains(view_res, att_url)

        # Seller unpins -> Pinned tab reflects empty state
        self.client.post(pin_url)
        msg.refresh_from_db()
        self.assertFalse(msg.is_pinned)
