from django.urls import path

from . import views
from .views import load_recipients, parish_treasurer_details

urlpatterns = [
    # ------------------------------------------------------------------
    #  FINANCE HOME
    # ------------------------------------------------------------------
    path(
        "finance/",
        views.accountant_finance_home,
        name="accountant_finance_home",
    ),

    # ------------------------------------------------------------------
    #  OFFERINGS
    # ------------------------------------------------------------------
    path(
        "offerings/create/",
        views.AccountantOfferingsCreateView.as_view(),
        name="accountant_offerings_create",
    ),
    path(
        "offerings/",
        views.AccountantOfferingsListView.as_view(),
        name="accountant_offerings_list",
    ),
    path(
        "offerings/update/<int:pk>/",
        views.AccountantOfferingsUpdateView.as_view(),
        name="accountant_offerings_update",
    ),
    path(
        "offerings/delete/<int:pk>/",
        views.AccountantOfferingsDeleteView.as_view(),
        name="accountant_offerings_delete",
    ),

    # ------------------------------------------------------------------
    #  TITHES
    # ------------------------------------------------------------------
    path(
        "tithes/create/",
        views.accountant_create_multiple_tithes,
        name="accountant_create_tithe",
    ),
    path(
        "tithes/update/<int:tithe_id>/",
        views.accountant_create_or_update_tithe,
        name="accountant_update_tithe",
    ),
    path(
        "tithes/",
        views.accountant_tithe_list,
        name="accountant_tithe_list",
    ),
    path(
        "tithes/delete/<int:tithe_id>/",
        views.accountant_delete_tithe,
        name="accountant_delete_tithe",
    ),

    # ------------------------------------------------------------------
    #  FACILITY RENTING
    # ------------------------------------------------------------------
    path(
        "facility-renting/create/",
        views.accountant_facility_renting_create,
        name="accountant_facility_renting_create",
    ),
    path(
        "facility-renting/<int:pk>/update/",
        views.accountant_facility_renting_update,
        name="accountant_facility_renting_update",
    ),
    path(
        "facility-renting/",
        views.accountant_facility_renting_list,
        name="accountant_facility_renting_list",
    ),
    path(
        "facility-renting/<int:pk>/delete/",
        views.accountant_facility_renting_delete,
        name="accountant_facility_renting_delete",
    ),

    # ------------------------------------------------------------------
    #  SPECIAL CONTRIBUTIONS & DONATION ITEM FUNDS
    # ------------------------------------------------------------------
    path(
        "special-contributions/create/",
        views.accountant_special_contribution_form,
        name="accountant_special_contribution_create",
    ),
    path(
        "special-contributions/<int:pk>/edit/",
        views.accountant_special_contribution_form,
        name="accountant_special_contribution_update",
    ),
    path(
        "special-contributions/<int:pk>/delete/",
        views.accountant_special_contribution_delete,
        name="accountant_special_contribution_delete",
    ),
    path(
        "special-contributions/list/",
        views.accountant_special_contribution_list,
        name="accountant_special_contribution_list",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-fund/new/",
        views.accountant_donation_item_fund_form,
        name="accountant_donation_item_fund_create",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-fund/<int:pk>/edit/",
        views.accountant_donation_item_fund_form,
        name="accountant_donation_item_fund_update",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-funds/",
        views.accountant_donation_item_fund_list,
        name="accountant_donation_item_fund_list",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-fund/<int:pk>/delete/",
        views.accountant_donation_item_fund_delete,
        name="accountant_donation_item_fund_delete",
    ),
    path(
        "donation-item-funds/all/",
        views.accountant_all_donation_item_funds,
        name="accountant_all_donation_item_funds",
    ),

        # ------------------------------------------------------------------
    #  EXPENDITURES
    #   - /accountant/expenditures/        => Category List (landing)
    #   - /accountant/expenditures/all/    => Expenditures by Category (full report)
    #   - /accountant/expenditures/create/ => Create Expenditure
    # ------------------------------------------------------------------
    path(
        "expenditures/",
        views.accountant_expenditure_list,
        name="accountant_expenditure_list",
    ),
    path(
        "expenditures/all/",
        views.accountant_expenditure_list_all,
        name="accountant_expenditure_list_all",
    ),
    path(
        "expenditures/create/",
        views.accountant_expenditure_create,
        name="accountant_expenditure_create",
    ),
    path(
        "expenditures/<int:pk>/edit/",
        views.accountant_expenditure_update,
        name="accountant_expenditure_update",
    ),
    path(
        "expenditures/<int:pk>/delete/",
        views.accountant_expenditure_delete,
        name="accountant_expenditure_delete",
    ),




    # ------------------------------------------------------------------
    #  FINANCE REPORT
    # ------------------------------------------------------------------
    path(
        "reports/",
        views.accountant_finance_report,
        name="accountant_finance_report",
    ),

    # ------------------------------------------------------------------
    #  PROPERTIES
    # ------------------------------------------------------------------
    path(
        "properties/",
        views.accountant_properties_home,
        name="accountant_properties_home",
    ),
    path(
        "properties/create-assets/",
        views.accountant_create_church_assets,
        name="accountant_create_church_assets",
    ),
    path(
        "properties/upload-assets-media/",
        views.accountant_upload_church_asset_media,
        name="accountant_upload_church_asset_media",
    ),
    path(
        "properties/church-assets/",
        views.accountant_church_assets_view,
        name="accountant_church_assets_list",
    ),
    path(
        "properties/church-assets/update/<int:asset_id>/",
        views.accountant_update_church_asset,
        name="accountant_update_church_asset",
    ),
    path(
        "properties/church-assets/detail/<int:asset_id>/",
        views.accountant_church_asset_detail,
        name="accountant_church_asset_detail",
    ),
    path(
        "properties/church-assets/delete/<int:asset_id>/",
        views.accountant_delete_church_asset,
        name="accountant_delete_church_asset",
    ),
    path(
        "properties/delete-media/<int:media_id>/",
        views.accountant_delete_church_asset_media,
        name="accountant_delete_church_asset_media",
    ),
    path(
        "properties/church-assets/<int:asset_id>/upload-additional-media/",
        views.accountant_upload_additional_church_asset_media,
        name="accountant_upload_additional_church_asset_media",
    ),

    # ------------------------------------------------------------------
    #  NEWS
    # ------------------------------------------------------------------
    path(
        "news/create/",
        views.accountant_create_news_view,
        name="accountant_create_news",
    ),
    path(
        "news/list/",
        views.accountant_news_list_view,
        name="accountant_news_list",
    ),
    path(
        "news/<int:pk>/",
        views.accountant_news_detail_view,
        name="accountant_news_detail",
    ),
    path(
        "news/<int:pk>/delete/",
        views.accountant_delete_news_view,
        name="accountant_delete_news",
    ),
    path(
        "news/<int:pk>/edit/",
        views.accountant_create_news_view,
        name="accountant_edit_news",
    ),
    path(
        "home/news/",
        views.accountant_news_home,
        name="accountant_news_home",
    ),

    # ------------------------------------------------------------------
    #  NOTIFICATIONS
    # ------------------------------------------------------------------
    path(
        "notifications/",
        views.accountant_notifications_home,
        name="accountant_notifications_home",
    ),
    path(
        "notifications/create/",
        views.accountant_create_notification,
        name="accountant_create_notification",
    ),
    path(
        "notifications/list/",
        views.accountant_notification_list,
        name="accountant_notification_list",
    ),
    path(
        "notifications/delete/<str:delete_type>/<str:identifier>/",
        views.accountant_delete_notification,
        name="accountant_delete_notification",
    ),
    path(
        "load_recipients/",
        load_recipients,
        name="load_recipients",
    ),

    # ------------------------------------------------------------------
    #  PARISH TREASURER DETAILS
    # ------------------------------------------------------------------
    path(
        "treasurer/details/",
        parish_treasurer_details,
        name="parish_treasurer_details",
    ),
]
