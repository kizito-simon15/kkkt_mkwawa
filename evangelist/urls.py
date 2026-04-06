from django.urls import path, include
from . import views

urlpatterns = [
    # -------------------- Finance --------------------
    path("finance/", include("evangelist.finance_urls")),

    # -------------------- Details --------------------
    path("evangelist/details/", views.evangelist_details, name="evangelist_details"),

    # -------------------- Leaders --------------------
    path("evangelist/leaders/home/", views.evangelist_leaders_home, name="evangelist_leaders_home"),
    path("evangelist/leaders/", views.evangelist_leader_list_view, name="evangelist_leader_list"),
    path("evangelist/inactive/leaders/", views.evangelist_inactive_leader_list_view, name="evangelist_inactive_leader_list"),
    path("evangelist/leaders/<int:pk>/detail/", views.evangelist_leader_detail_view, name="evangelist_leader_detail"),

    # -------------------- Members --------------------
    path("evangelist/members/home/", views.evangelist_members_home, name="evangelist_members_home"),
    path("evangelist/members/list/", views.evangelist_church_member_list, name="evangelist_church_member_list"),
    path("evangelist/inactive/members/list/", views.evangelist_inactive_church_member_list, name="evangelist_inactive_church_member_list"),
    path("evangelist/members/create/", views.evangelist_create_church_member, name="evangelist_create_church_member"),
    path("evangelist/members/<int:pk>/detail/", views.evangelist_church_member_detail, name="evangelist_church_member_detail"),

    # -------------------- SMS Center --------------------
    path("evangelist/sms/", views.evangelist_sms_home, name="evangelist_sms_home"),
    path("evangelist/sms/compose/", views.evangelist_sms_compose, name="evangelist_sms_compose"),
    path("evangelist/sms/sent/", views.evangelist_sms_sent, name="evangelist_sms_sent"),
    path("evangelist/sms/inbox/", views.evangelist_sms_inbox, name="evangelist_sms_inbox"),

    # -------------------- Chatbot --------------------
    path("help/chatbot/evangelist/", views.evangelist_chatbot_view, name="evangelist_chatbot"),

    # -------------------- News --------------------
    path("evangelist/home/news/", views.evangelist_news_home, name="evangelist_news_home"),
    path("evangelist/news/list/", views.evangelist_news_list_view, name="evangelist_news_list"),
    path("evangelist/create/news/", views.evangelist_create_news_view, name="evangelist_create_news"),
    path("evangelist/news/<int:pk>/", views.evangelist_news_detail_view, name="evangelist_news_detail"),
    path("evangelist/news/<int:pk>/delete/", views.evangelist_delete_news_view, name="evangelist_delete_news"),
    path("evangelist/news/<int:pk>/edit/", views.evangelist_create_news_view, name="evangelist_edit_news"),

    # -------------------- Notifications --------------------
    path("evangelist/notifications/", views.evangelist_notifications_view, name="evangelist_notifications"),

    # -------------------- Offering Categories --------------------
    path(
        "evangelist-offering-categories/",
        views.EvangelistOfferingCategoryListView.as_view(),
        name="evangelist_offering_category_list",
    ),

    # -------------------- Reports --------------------
    path("evangelist-report/create/", views.evangelist_report_create, name="evangelist_report_create"),
]
