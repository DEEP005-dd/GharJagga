from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("buy/", views.buy_property, name="buy"),
    path("sell/", views.sell_property, name="sell"),
    path("agents/", views.agents_directory, name="agents"),
    path("about/", views.about_us, name="about"),
    path("login/", RedirectView.as_view(pattern_name="accounts:login", permanent=False), name="login"),
    path("register/", RedirectView.as_view(pattern_name="accounts:register", permanent=False), name="register"),
]
