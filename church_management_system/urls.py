from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView

urlpatterns = [
    path("", include("website.urls")),

    path("djadmin/", admin.site.urls),

    path(
        "admin/",
        RedirectView.as_view(
            pattern_name="admin_dashboard",
            permanent=False,
        ),
        name="admin_redirect",
    ),

    path("accounts/", include("church_management_system.accounts.urls")),
    path("accounts/", include("django.contrib.auth.urls")),

    path("settings/", include("settings.urls")),
    path("members/", include("members.urls")),
    path("leaders/", include("leaders.urls")),
    path("news/", include("news.urls")),
    path("finance/", include("finance.urls")),
    path("sacraments/", include("sacraments.urls")),
    path("properties/", include("properties.urls")),
    path("notifications/", include("notifications.urls")),
    path("sms/", include("sms.urls")),
    path("churchmember/", include("churchmember.urls")),
    path("secretary/", include("secretary.urls")),
    path("accountant/", include("accountant.urls")),
    path("analysis/", include("analysis.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path("languages/", include("languages.urls")),
    path("pastor/", include("pastor.urls")),
    path("evangelist/", include("evangelist.urls")),
]

handler403 = "church_management_system.accounts.views.custom_permission_denied_view"

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
