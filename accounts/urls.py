from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard_redirect_view, name="dashboard"),
    path("dashboard/buyer/", views.buyer_dashboard, name="buyer_dashboard"),
    path("dashboard/buyer/activity/", views.buyer_activity, name="buyer_activity"),
    path("dashboard/buyer/favorites/", views.buyer_favorites, name="buyer_favorites"),
    path("dashboard/buyer/inquiries/", views.buyer_inquiries, name="buyer_inquiries"),
    path("dashboard/seller/", views.seller_dashboard, name="seller_dashboard"),
    path("dashboard/seller/activity/", views.seller_activity, name="seller_activity"),
    path("dashboard/seller/properties/add/", views.seller_add_property, name="seller_add_property"),
    path("dashboard/seller/listings/", views.seller_listings, name="seller_listings"),
    path("dashboard/seller/listings/<int:pk>/edit/", views.seller_edit_property, name="seller_edit_property"),
    path("dashboard/seller/listings/<int:pk>/toggle-status/", views.seller_toggle_status, name="seller_toggle_status"),
    path("dashboard/seller/listings/<int:pk>/delete/", views.seller_delete_property, name="seller_delete_property"),
    path("dashboard/seller/inquiries/", views.seller_inquiries, name="seller_inquiries"),
    path("dashboard/seller/messages/", views.seller_messages, name="seller_messages"),
    path("dashboard/agent/", views.agent_dashboard, name="agent_dashboard"),
    path("dashboard/agent/listings/", views.agent_listings, name="agent_listings"),
    path("dashboard/agent/verification/", views.agent_verification, name="agent_verification"),
    path("dashboard/admin/", views.admin_dashboard, name="admin_dashboard"),
    path("dashboard/admin/users/", views.admin_users, name="admin_users"),
    path("dashboard/admin/users/<int:pk>/", views.admin_user_detail, name="admin_user_detail"),
    path("dashboard/admin/users/<int:pk>/suspend/", views.admin_user_suspend, name="admin_user_suspend"),
    path("dashboard/admin/users/<int:pk>/unsuspend/", views.admin_user_unsuspend, name="admin_user_unsuspend"),
    path("dashboard/admin/activity/", views.admin_activity, name="admin_activity"),
    path("dashboard/admin/moderation/", views.admin_moderation_queue, name="admin_moderation_queue"),
    path("dashboard/admin/moderation/<int:pk>/update/", views.admin_report_update, name="admin_report_update"),
    path("dashboard/admin/agent-verification/", views.admin_agent_verification, name="admin_agent_verification"),
    path("profile/", views.profile_view, name="profile"),
    path("profile/edit/", views.edit_profile_view, name="edit_profile"),
    path("profile/password/", views.change_password_view, name="change_password"),
]
