from django.urls import path
from . import views

app_name = "properties"

urlpatterns = [
    path("<int:pk>/", views.property_detail, name="detail"),
    path("<int:pk>/favorite/", views.toggle_favorite, name="toggle_favorite"),
    path("<int:pk>/inquire/", views.submit_inquiry, name="inquire"),
    path("<int:pk>/report/", views.submit_report, name="report"),
    path("reports/<int:pk>/delete/", views.delete_my_report, name="delete_my_report"),
]
