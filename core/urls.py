from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("buy/", views.buy_property, name="buy"),
    path("sell/", views.sell_property, name="sell"),
    path("agents/", views.agents_directory, name="agents"),
    path("about/", views.about_us, name="about"),
    path("login/", views.login_placeholder, name="login"),
    path("register/", views.register_placeholder, name="register"),
]
