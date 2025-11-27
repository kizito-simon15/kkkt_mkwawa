# church_management_system/urls.py

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView
from accounts.views import login_view

urlpatterns = [
    # ---------- Admin ----------
    # /admin/ → dashboard yako (custom), admin halisi uko /djadmin/
    path('admin/', RedirectView.as_view(url='/accounts/admin_dashboard/', permanent=False)),
    path('djadmin/', admin.site.urls),

    # ---------- Root → login ----------
    path('', login_view, name='root_login'),

    # ---------- Accounts (custom + Django auth) ----------
    # Kwanza routes zako za accounts
    path('accounts/', include('accounts.urls')),
    # Kisha ongeza Django auth urls ili kuhakikisha /accounts/login/, /accounts/logout/, n.k. zipo
    path('accounts/', include('django.contrib.auth.urls')),

    # ---------- Apps ----------
    path('settings/', include('settings.urls')),
    path('members/', include('members.urls')),
    path('leaders/', include('leaders.urls')),
    path('news/', include('news.urls')),
    path('finance/', include('finance.urls')),
    path('sacraments/', include('sacraments.urls')),
    path('properties/', include('properties.urls')),
    path('notifications/', include('notifications.urls')),
    path('sms/', include('sms.urls')),
    path('churchmember/', include('churchmember.urls')),
    path('secretary/', include('secretary.urls')),
    path('accountant/', include('accountant.urls')),
    path('analysis/', include('analysis.urls')),
    path('i18n/', include('django.conf.urls.i18n')),
    path('languages/', include('languages.urls')),
    path('pastor/', include('pastor.urls')),
    path('evangelist/', include('evangelist.urls')),
]

# ---------- Dev static/media (runserver) ----------
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    # si lazima, lakini huwezi kuumia kuiweka:
    urlpatterns += static(settings.STATIC_URL, document_root=getattr(settings, "STATIC_ROOT", None))
