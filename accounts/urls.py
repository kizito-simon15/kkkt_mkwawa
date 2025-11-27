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

    # 🖼️ Profile pictures
    path("upload_profile_picture/", views.upload_profile_picture, name="upload_profile_picture"),
    path("members_upload_profile_picture/", views.member_upload_profile_picture, name="member_upload_profile_picture"),
    path("accountant_upload_profile_picture/", views.accountant_upload_profile_picture, name="accountant_upload_profile_picture"),
    path("secretary_upload_profile_picture/", views.secretary_upload_profile_picture, name="secretary_upload_profile_picture"),
    path("remove_profile_picture/", views.remove_profile_picture, name="remove_profile_picture"),
    path("member_remove_profile_picture/", views.member_remove_profile_picture, name="member_remove_profile_picture"),

    # 👤 Admin profile
    path("superuser/detail/", views.superuser_detail_view, name="superuser_detail"),
    path("admin/update/", views.admin_update_view, name="admin_update"),

    # 📨 Account flows
    path("request-account/", views.request_account, name="request_account"),
    path("forgot-password/", views.forgot_password, name="forgot_password"),

    # 👥 User management (✅ added and confirmed)
    path("users/", views.user_list_view, name="user_list_view"),
    path("users/create/", views.create_user_view, name="create_user_view"),
]
