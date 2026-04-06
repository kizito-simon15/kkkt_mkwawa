# finance/urls.py
from django.urls import path
from . import views
from . import chair_views  # ✅ Finance Chair extra views (details, leaders, members)

urlpatterns = [
    # ---------------- Home / Diagnostics ----------------
    path("", views.finance_home, name="finance_home"),
    path("no-access/", views.finance_no_access, name="finance_no_access"),
    path("whoami/", views.finance_whoami, name="finance_whoami"),

    # ---------------- Finance-side Evangelist Finance ----------------
    path(
        "evangelist-records/",
        views.finance_evangelist_records,
        name="finance_evangelist_records",
    ),
    path(
        "evangelist-records/detail/",
        views.finance_evangelist_record_detail,
        name="finance_evangelist_record_detail",
    ),
    path(
        "evangelist-summary/",
        views.finance_evangelist_street_summary,
        name="finance_evangelist_street_summary",
    ),
    path(
        "evangelist-summary/detail/",
        views.finance_evangelist_street_detail,
        name="finance_evangelist_street_detail",
    ),

    # ---------------- Offerings ----------------
    path(
        "offering/category/<int:cat_pk>/create/",
        views.OfferingsCreateByCategoryView.as_view(),
        name="offering_create_by_category",
    ),
    path(
        "offerings/list/",
        views.OfferingsListView.as_view(),
        name="offerings_list",
    ),
    path(
        "offering/category/<int:cat_pk>/update/<int:pk>/",
        views.OfferingsUpdateByCategoryView.as_view(),
        name="offerings_update_by_category",
    ),
    path(
        "offerings/delete/<int:pk>/",
        views.OfferingsDeleteView.as_view(),
        name="offerings_delete",
    ),

    # Offerings by category (FBV)
    path(
        "offering/category/<int:cat_pk>/offerings/",
        views.offerings_by_category_list,
        name="offerings_by_category_list",
    ),

    # ---------------- Facility renting ----------------
    path(
        "facility-renting/create/",
        views.facility_renting_create,
        name="facility_renting_create",
    ),
    path(
        "facility-renting/<int:pk>/update/",
        views.facility_renting_update,
        name="facility_renting_update",
    ),
    path(
        "facility-renting/list/",
        views.facility_renting_list,
        name="facility_renting_list",
    ),
    path(
        "facility-renting/delete/<int:pk>/",
        views.facility_renting_delete,
        name="facility_renting_delete",
    ),

    # ---------------- Special contributions + donors ----------------
    path(
        "special-contributions/create/",
        views.special_contribution_form,
        name="special_contribution_create",
    ),
    path(
        "special-contributions/<int:pk>/edit/",
        views.special_contribution_form,
        name="special_contribution_update",
    ),
    path(
        "special-contributions/<int:pk>/delete/",
        views.special_contribution_delete,
        name="special_contribution_delete",
    ),
    path(
        "special-contributions/list/",
        views.special_contribution_list,
        name="special_contribution_list",
    ),

    path(
        "special-contributions/<int:contribution_id>/donation-item-fund/new/",
        views.donation_item_fund_form,
        name="donation_item_fund_create",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-fund/<int:pk>/edit/",
        views.donation_item_fund_form,
        name="donation_item_fund_update",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-funds/",
        views.donation_item_fund_list,
        name="donation_item_fund_list",
    ),
    path(
        "special-contributions/<int:contribution_id>/donation-item-fund/<int:pk>/delete/",
        views.donation_item_fund_delete,
        name="donation_item_fund_delete",
    ),

    # Donors — muhtasari wa michango yote
    path(
        "donation-item-funds/all/",
        views.all_donation_item_funds,
        name="all_donation_item_funds",
    ),

    # ---------------- Pledges ----------------
    path("pledge/create/", views.pledge_create_view, name="pledge_create"),
    path("pledge/update/<int:pk>/", views.pledge_create_view, name="pledge_update"),
    path("pledges/list/", views.pledge_list_view, name="pledge_list"),
    path("pledge/delete/<int:pk>/", views.pledge_delete_view, name="pledge_delete"),
    path("pledge/<int:pk>/reduce/", views.pledge_reduce, name="pledge_reduce"),

    # ---------------- Categories & expenditures ----------------
    path("category/create/", views.category_create, name="category_create"),
    path("all/category/list/", views.category_list, name="category_list"),
    path("category/<int:pk>/update/", views.category_update, name="category_update"),
    path("category/<int:pk>/delete/", views.category_delete, name="category_delete"),

    path(
        "expenditure/<int:category_pk>/create/",
        views.expenditure_create,
        name="expenditure_create",
    ),
    path(
        "expenditure/<int:pk>/update/",
        views.expenditure_update,
        name="expenditure_update",
    ),
    path(
        "expenditure/all/",
        views.expenditure_list_all,
        name="expenditure_list_all",
    ),
    path(
        "expenditure/<int:pk>/delete/",
        views.expenditure_delete,
        name="expenditure_delete",
    ),
    path(
        "category/<int:category_pk>/expenditures/",
        views.category_expenditure_list,
        name="category_expenditure_list",
    ),

    # ---------------- Reports ----------------
    path(
        "report/general/",
        views.finance_general_report,
        name="finance_general_report",
    ),
    path(
        "report/print/",
        views.finance_report_printable,
        name="finance_report_printable",
    ),

    # ---------------- Treasurer ----------------
    path(
        "requests/new/",
        views.treasurer_request_create,
        name="treasurer_request_create",
    ),
    path("requests/", views.treasurer_request_list, name="treasurer_request_list"),
    path(
        "requests/<int:pk>/release/",
        views.treasurer_release_funds,
        name="treasurer_release_funds",
    ),

    # ---------------- Finance Chair ----------------
    # Dashboard + approvals za matumizi
    path(
        "finance-chair/",
        views.finance_chair_dashboard,
        name="finance_chair_dashboard",
    ),
    path(
        "finance-chair/requests/<int:pk>/",
        views.finance_chair_request_detail,
        name="finance_chair_request_detail",
    ),
    path(
        "finance-chair/requests/<int:pk>/approve/",
        views.finance_chair_approve,
        name="finance_chair_approve",
    ),
    path(
        "finance-chair/requests/<int:pk>/reject/",
        views.finance_chair_reject,
        name="finance_chair_reject",
    ),

    # ✅ Finance Chair extra pages: Details + Profile Picture + Members + Leaders
    path(
        "finance-chair/details/",
        chair_views.finance_chair_details,
        name="finance_chair_details",
    ),
    path(
        "finance-chair/profile-picture/upload/",
        views.finance_chair_upload_profile_picture,
        name="finance_chair_upload_profile_picture",
    ),

    path(
        "finance-chair/members/",
        chair_views.finance_chair_member_list,
        name="finance_chair_member_list",
    ),
    path(
        "finance-chair/members/<int:pk>/detail/",
        chair_views.finance_chair_member_detail,
        name="finance_chair_member_detail",
    ),

    path(
        "finance-chair/leaders/",
        chair_views.finance_chair_leader_list,
        name="finance_chair_leader_list",
    ),
    path(
        "finance-chair/leaders/<int:pk>/detail/",
        chair_views.finance_chair_leader_detail,
        name="finance_chair_leader_detail",
    ),

    # ---- Finance Chair Reports (VIEW ONLY) ----
    path(
        "finance-chair/reports/offerings/",
        views.finance_chair_offerings_report,
        name="finance_chair_offerings_report",
    ),
    path(
        "finance-chair/reports/pledges/",
        views.finance_chair_pledges_report,
        name="finance_chair_pledges_report",
    ),
    path(
        "finance-chair/reports/special-contributions/",
        views.finance_chair_special_contributions_report,
        name="finance_chair_special_contributions_report",
    ),
    path(
        "finance-chair/reports/facility-renting/",
        views.finance_chair_facility_renting_report,
        name="finance_chair_facility_renting_report",
    ),

    # ---------------- Offering categories ----------------
    path(
        "offering-category/create/",
        views.offering_category_create,
        name="offering_category_create",
    ),
    path(
        "offering-category/<int:pk>/update/",
        views.offering_category_update,
        name="offering_category_update",
    ),
    path(
        "offering-category/list/",
        views.offering_category_list,
        name="offering_category_list",
    ),
    path(
        "offering-category/<int:pk>/delete/",
        views.offering_category_delete,
        name="offering_category_delete",
    ),
]
