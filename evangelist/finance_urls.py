from django.urls import path
from . import finance_views

urlpatterns = [
    # -------------------- Dashboard --------------------
    path("", finance_views.finance_dashboard, name="evangelist_finance_dashboard"),

    # -------------------- Combined Finance --------------------
    path("list/", finance_views.finance_list, name="evangelist_finance_list"),
    path("detail/", finance_views.finance_detail, name="evangelist_finance_detail"),

    # -------------------- Summary / Breakdown --------------------
    path(
        "summary/",
        finance_views.finance_street_summary,
        name="evangelist_finance_street_summary",
    ),
    path(
        "summary/detail/",
        finance_views.finance_street_detail,
        name="evangelist_finance_street_detail",
    ),

    # -------------------- Reports --------------------
    path("reports/", finance_views.finance_reports, name="evangelist_finance_reports"),
    path("reports/daily/", finance_views.daily_report, name="evangelist_daily_report"),
    path("reports/monthly/", finance_views.monthly_report, name="evangelist_monthly_report"),
    path("reports/yearly/", finance_views.yearly_report, name="evangelist_yearly_report"),

    # -------------------- Pledges --------------------
    path("pledges/", finance_views.pledge_list, name="evangelist_pledge_list"),
    path("pledges/add/", finance_views.pledge_form, name="evangelist_pledge_add"),
    path("pledges/detail/", finance_views.pledge_detail, name="evangelist_pledge_detail"),

    # -------------------- Special Contributions --------------------
    path(
        "special-contributions/",
        finance_views.special_contribution_list,
        name="evangelist_special_contribution_list",
    ),
    path(
        "special-contributions/add/",
        finance_views.special_contribution_form,
        name="evangelist_special_contribution_add",
    ),
    path(
        "special-contributions/detail/",
        finance_views.special_contribution_detail,
        name="evangelist_special_contribution_detail",
    ),

    # -------------------- Offerings --------------------
    path("offerings/", finance_views.offering_list, name="evangelist_offering_list"),
    path("offerings/add/", finance_views.offering_form, name="evangelist_offering_add"),
    path("offerings/detail/", finance_views.offering_detail, name="evangelist_offering_detail"),
]
