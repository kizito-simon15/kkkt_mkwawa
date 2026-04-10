from django.urls import path
from .views import (
    announcement_create,
    announcement_delete,
    announcement_detail_public,
    announcement_list,
    announcement_update,
    index,
)

urlpatterns = [
    path("", index, name="website_home"),

    # public
    path("announcement/<int:pk>/", announcement_detail_public, name="website_announcement_detail_public"),

    # admin/staff panel
    path("announcements/", announcement_list, name="website_announcement_list"),
    path("announcements/create/", announcement_create, name="website_announcement_create"),
    path("announcements/<int:pk>/edit/", announcement_update, name="website_announcement_update"),
    path("announcements/<int:pk>/delete/", announcement_delete, name="website_announcement_delete"),
]
