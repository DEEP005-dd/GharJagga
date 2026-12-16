from django.contrib import admin

from .models import Favorite, Property, PropertyDocument, PropertyImage, PropertyInquiry, PropertyReport


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "listing_type", "price", "city", "status", "is_approved", "created_at")
    list_filter = ("category", "listing_type", "status", "is_approved")
    search_fields = ("title", "city", "pinned_location", "owner__email")


@admin.register(PropertyReport)
class PropertyReportAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "reason", "status", "reporter", "reviewed_by", "created_at")
    list_filter = ("status", "reason")
    search_fields = ("property__title", "reporter__email", "details", "admin_notes")


admin.site.register(PropertyImage)
admin.site.register(PropertyDocument)
admin.site.register(Favorite)
admin.site.register(PropertyInquiry)
