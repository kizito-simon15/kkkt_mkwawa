from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone

from .models import WebsiteAnnouncement


def index(request):
    today = timezone.localdate()

    announcements = WebsiteAnnouncement.objects.filter(
        is_active=True
    ).filter(
        Q(start_date__isnull=True) | Q(start_date__lte=today),
        Q(end_date__isnull=True) | Q(end_date__gte=today),
    )

    homepage_announcements = announcements.filter(show_on_homepage=True)[:3]
    ticker_announcements = announcements.filter(show_on_ticker=True)[:8]

    context = {
        "homepage_announcements": homepage_announcements,
        "ticker_announcements": ticker_announcements,
    }
    return render(request, "website/index.html", context)
