from django.contrib import admin
from .models import WebsiteAnnouncement


@admin.register(WebsiteAnnouncement)
class WebsiteAnnouncementAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "badge_text",
        "is_active",
        "show_on_homepage",
        "show_on_ticker",
        "start_date",
        "end_date",
        "sort_order",
        "created_at",
    )
    list_filter = (
        "is_active",
        "show_on_homepage",
        "show_on_ticker",
        "start_date",
        "end_date",
    )
    search_fields = ("title", "summary", "content", "event_time_text")
    list_editable = (
        "is_active",
        "show_on_homepage",
        "show_on_ticker",
        "sort_order",
    )

    fieldsets = (
        (
            "Announcement Content",
            {
                "fields": (
                    "badge_text",
                    "title",
                    "summary",
                    "content",
                    "image",
                    "event_time_text",
                )
            },
        ),
        (
            "Button / Link",
            {
                "fields": (
                    "button_text",
                    "button_url",
                )
            },
        ),
        (
            "Display Settings",
            {
                "fields": (
                    "is_active",
                    "show_on_homepage",
                    "show_on_ticker",
                    "start_date",
                    "end_date",
                    "sort_order",
                )
            },
        ),
    )
