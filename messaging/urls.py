from django.urls import path

from . import views

app_name = "messaging"

urlpatterns = [
    path("", views.inbox_view, name="inbox"),
    path("start/<int:property_id>/", views.start_chat_view, name="start"),
    path("attachment/<int:message_id>/", views.attachment_view, name="attachment"),
    path("pin/<int:message_id>/", views.toggle_pin_view, name="toggle_pin"),
    path("<int:room_id>/", views.room_view, name="room"),
]
