
from django.contrib import admin

from .models import (
    Gallery,
    Photo,
    GalleryLoginToken,
    GalleryDownloadToken,
)


class PhotoInline(admin.TabularInline):
    model = Photo
    extra = 5
    max_num = None
    fields = (
        "image",
        "caption",
        "uploaded_at",
    )
    readonly_fields = ("uploaded_at",)


@admin.register(Gallery)
class GalleryAdmin(admin.ModelAdmin):
    list_display = (
        "client_name",
        "client_email",
        "title",
        "booking",
        "photo_count",
        "is_published",
        "created_at",
    )

    list_filter = (
        "is_published",
        "created_at",
    )

    search_fields = (
        "client_name",
        "client_email",
        "title",
    )

    ordering = ("-created_at",)

    inlines = [PhotoInline]

    @admin.display(description="Total Photos")
    def photo_count(self, obj):
        return obj.photos.count()


@admin.register(GalleryLoginToken)
class GalleryLoginTokenAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "created_at",
        "expires_at",
        "is_used",
    )

    search_fields = ("email",)
    list_filter = ("is_used",)


@admin.register(GalleryDownloadToken)
class GalleryDownloadTokenAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "created_at",
        "expires_at",
    )

    search_fields = ("email",)
