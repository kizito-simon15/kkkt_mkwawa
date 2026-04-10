from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import WebsiteAnnouncementForm
from .models import WebsiteAnnouncement


def active_announcements_queryset():
    today = timezone.localdate()

    return WebsiteAnnouncement.objects.filter(
        is_active=True
    ).filter(
        Q(start_date__isnull=True) | Q(start_date__lte=today),
        Q(end_date__isnull=True) | Q(end_date__gte=today),
    )


def index(request):
    announcements = active_announcements_queryset()

    homepage_announcements = announcements.filter(show_on_homepage=True)[:3]
    ticker_announcements = announcements.filter(show_on_ticker=True)[:8]

    context = {
        "homepage_announcements": homepage_announcements,
        "ticker_announcements": ticker_announcements,
    }
    return render(request, "website/index.html", context)


def announcement_detail_public(request, pk):
    announcement = get_object_or_404(active_announcements_queryset(), pk=pk)

    context = {
        "announcement": announcement,
        "ticker_announcements": active_announcements_queryset().filter(show_on_ticker=True)[:8],
    }
    return render(request, "website/announcement_detail_public.html", context)


def is_website_manager(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


website_manager_required = user_passes_test(
    is_website_manager,
    login_url="/accounts/login/",
)


@website_manager_required
def announcement_list(request):
    announcements = WebsiteAnnouncement.objects.all()
    return render(
        request,
        "website/announcement_list.html",
        {"announcements": announcements},
    )


@website_manager_required
def announcement_create(request):
    if request.method == "POST":
        form = WebsiteAnnouncementForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Tangazo limeongezwa vizuri.")
            return redirect("website_announcement_list")
    else:
        form = WebsiteAnnouncementForm()

    return render(
        request,
        "website/announcement_form.html",
        {
            "form": form,
            "page_title": "Ongeza Tangazo Jipya",
            "submit_text": "Hifadhi Tangazo",
            "is_edit": False,
        },
    )


@website_manager_required
def announcement_update(request, pk):
    announcement = get_object_or_404(WebsiteAnnouncement, pk=pk)

    if request.method == "POST":
        form = WebsiteAnnouncementForm(request.POST, request.FILES, instance=announcement)
        if form.is_valid():
            form.save()
            messages.success(request, "Tangazo limehaririwa vizuri.")
            return redirect("website_announcement_list")
    else:
        form = WebsiteAnnouncementForm(instance=announcement)

    return render(
        request,
        "website/announcement_form.html",
        {
            "form": form,
            "announcement": announcement,
            "page_title": "Hariri Tangazo",
            "submit_text": "Hifadhi Mabadiliko",
            "is_edit": True,
        },
    )


@website_manager_required
def announcement_delete(request, pk):
    announcement = get_object_or_404(WebsiteAnnouncement, pk=pk)

    if request.method == "POST":
        announcement.delete()
        messages.success(request, "Tangazo limefutwa.")
        return redirect("website_announcement_list")

    return render(
        request,
        "website/announcement_confirm_delete.html",
        {"announcement": announcement},
    )
