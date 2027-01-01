from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import Notification, SellerVerificationRequest, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "full_name", "username", "role", "is_verified", "is_active")
    list_filter = ("role", "is_verified", "is_active", "is_staff")
    search_fields = ("email", "full_name", "username", "phone_number")
    ordering = ("-date_joined",)

    fieldsets = (
        (None, {"fields": ("email", "username", "password")}),
        ("Personal Info", {"fields": ("full_name", "phone_number", "profile_picture")}),
        ("Role & Verification", {"fields": ("role", "is_verified", "terms_accepted", "terms_accepted_at")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Important Dates", {"fields": ("last_login", "date_joined")}),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "full_name", "phone_number", "role", "password1", "password2"),
            },
        ),
    )


@admin.register(SellerVerificationRequest)
class SellerVerificationRequestAdmin(admin.ModelAdmin):
    list_display = ("seller", "attempt_number", "full_legal_name", "status", "created_at", "reviewed_at")
    list_filter = ("status", "created_at")
    search_fields = ("seller__email", "seller__full_name", "full_legal_name")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("-created_at",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "category", "level", "title", "is_read", "created_at")
    list_filter = ("category", "level", "is_read", "created_at")
    search_fields = ("recipient__email", "recipient__full_name", "title", "message")
    readonly_fields = ("created_at", "read_at")
    ordering = ("-created_at",)
