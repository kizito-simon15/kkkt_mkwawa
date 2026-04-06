# accounts/urls.py
from django.urls import path
from . import views

urlpatterns = [
    # 🔐 Auth routes
    path("", views.login_view, name="login"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    # 🏛️ Dashboards
    path("admin_dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("secretary_dashboard/", views.secretary_dashboard, name="secretary_dashboard"),
    path("accountant_dashboard/", views.accountant_dashboard, name="accountant_dashboard"),
    path("member_dashboard/", views.member_dashboard, name="member_dashboard"),
    path("pastor_dashboard/", views.pastor_dashboard, name="pastor_dashboard"),
    path("evangelist_dashboard/", views.evangelist_dashboard, name="evangelist_dashboard"),
    # 🚫 USIWEKE finance_chair_dashboard hapa – ipo kwenye app ya finance

    # =========================================================
    # 👥 MEMBER (WASHIRIKA) ROUTES ✅ (sidebar ifanye kazi)
    # =========================================================
    # NOTE: Hizi views lazima ziwepo kwenye accounts/views.py
    path("member/details/", views.member_details, name="member_details"),
    path("member/posts/", views.member_posts, name="member_posts"),
    path("member/notifications/", views.member_notifications, name="member_notifications"),
    path("member/tithe-history/", views.member_tithe_history, name="member_tithe_history"),

    # ✅ PLEDGES (list + create + detail/history)
    path("member/pledges/", views.member_pledges, name="member_pledges"),
    path("member/pledges/create/", views.member_pledge_create, name="member_pledge_create"),
    path("member/pledges/<int:pk>/", views.member_pledge_detail, name="member_pledge_detail"),

    path("member/help/", views.member_help, name="member_help"),

    # (optional) public page route
    path("public/", views.public_page, name="public_page"),

    # 🔗 Accountant dashboard boxes (shortcuts)
    path("accountant/general/", views.accountant_dashboard, name="accountant_general_analysis"),
    path("accountant/finance/", views.accountant_finance_home, name="accountant_finance_home"),
    path("accountant/properties/", views.accountant_properties_home, name="accountant_properties_home"),
    path("accountant/news/", views.accountant_news_home, name="accountant_news_home"),
    path("accountant/notifications/", views.accountant_notifications_home, name="accountant_notifications_home"),
    path("accountant/details/", views.parish_treasurer_details, name="parish_treasurer_details"),

    # 💸 Accountant – create expenditure (form with "send to Finance Chair")
    path("accountant/expenditures/create/", views.accountant_expenditure_create, name="accountant_expenditure_create"),
    path(
        "accountant/category/<int:category_pk>/expenditures/create/",
        views.accountant_expenditure_create,
        name="accountant_expenditure_create_by_category",
    ),

    # 🖼️ Profile pictures
    path("upload_profile_picture/", views.upload_profile_picture, name="upload_profile_picture"),
    path("members_upload_profile_picture/", views.member_upload_profile_picture, name="member_upload_profile_picture"),
    path(
        "accountant_upload_profile_picture/",
        views.accountant_upload_profile_picture,
        name="accountant_upload_profile_picture",
    ),
    path(
        "secretary_upload_profile_picture/",
        views.secretary_upload_profile_picture,
        name="secretary_upload_profile_picture",
    ),
    path("pastor_upload_profile_picture/", views.pastor_upload_profile_picture, name="pastor_upload_profile_picture"),
    path(
        "evangelist_upload_profile_picture/",
        views.evangelist_upload_profile_picture,
        name="evangelist_upload_profile_picture",
    ),
    path("remove_profile_picture/", views.remove_profile_picture, name="remove_profile_picture"),
    path("member_remove_profile_picture/", views.member_remove_profile_picture, name="member_remove_profile_picture"),

    # 👤 Admin profile
    path("superuser/detail/", views.superuser_detail_view, name="superuser_detail"),
    path("admin/update/", views.admin_update_view, name="admin_update"),

    # 📨 Account flows
    path("request-account/", views.request_account, name="request_account"),
    path("forgot-password/", views.forgot_password, name="forgot_password"),

    # 👥 User management
    path("users/", views.user_list_view, name="user_list_view"),
    path("users/create/", views.create_user_view, name="create_user_view"),
]
