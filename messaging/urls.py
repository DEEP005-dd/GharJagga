from django.urls import path

from . import views

app_name = "messaging"

urlpatterns = [
    path("", views.inbox_view, name="inbox"),
    path("start/<int:property_id>/", views.start_chat_view, name="start"),
    path("<int:room_id>/", views.room_view, name="room"),
]
