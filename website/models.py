from django.db import models
from django.utils import timezone


class WebsiteAnnouncement(models.Model):
    badge_text = models.CharField(
        max_length=60,
        default="Tangazo",
        help_text="Mfano: Tangazo, Tukio la Usharika, Taarifa Muhimu",
    )
    title = models.CharField(max_length=200)
    summary = models.CharField(
        max_length=300,
        help_text="Maelezo mafupi yanayoonekana kwenye homepage.",
    )
    content = models.TextField(blank=True)
    image = models.ImageField(
        upload_to="website_announcements/",
        blank=True,
        null=True,
    )

    event_time_text = models.CharField(
        max_length=150,
        blank=True,
        help_text="Mfano: Jumapili hii • 8:00 Mchana",
    )

    button_text = models.CharField(
        max_length=80,
        blank=True,
        help_text="Mfano: Soma zaidi",
    )
    button_url = models.CharField(
        max_length=255,
        blank=True,
        help_text="Mfano: /news/ au https://...",
    )

    is_active = models.BooleanField(default=True)
    show_on_homepage = models.BooleanField(default=True)
    show_on_ticker = models.BooleanField(default=True)

    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)

    sort_order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "-created_at"]
        verbose_name = "Website Announcement"
        verbose_name_plural = "Website Announcements"

    def __str__(self):
        return self.title

    @property
    def is_currently_visible(self):
        today = timezone.localdate()

        if not self.is_active:
            return False

        if self.start_date and self.start_date > today:
            return False

        if self.end_date and self.end_date < today:
            return False

        return True
