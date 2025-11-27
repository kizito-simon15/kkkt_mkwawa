# finance/report_context.py
from __future__ import annotations

import calendar
from decimal import Decimal
from datetime import datetime as dt, timedelta

from django.db.models import Sum, Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.timezone import now

# MODELS
from .models import (
    ExpenditureRequest, FinanceApprovalLog,  # not used directly, but safe to import
    Offerings, OfferingCategory, FacilityRenting,
    SpecialContribution, DonationItemFund, Pledge,
    Expenditure, Category,
)
from settings.models import Year
from members.models import ChurchMember


# ---------- helpers ----------
def _get_params(params_or_request):
    """Accept WSGIRequest or dict/QueryDict and return a dict-like .get interface."""
    if hasattr(params_or_request, "GET"):
        return params_or_request.GET  # it's a request
    return params_or_request or {}


def _field_exists(model, name: str) -> bool:
    try:
        model._meta.get_field(name)
        return True
    except Exception:
        return False


def _sum_between(model, amount_field: str, start, end, date_field: str):
    """Safely sum model.amount_field between start..end inclusive on date_field."""
    if not (model and _field_exists(model, amount_field) and _field_exists(model, date_field)):
        return 0
    return (
        model.objects.filter(**{f"{date_field}__gte": start, f"{date_field}__lte": end})
        .aggregate(total=Sum(amount_field))["total"]
        or 0
    )


def _sum_lt(model, amount_field: str, bound, date_field: str):
    if not (model and _field_exists(model, amount_field) and _field_exists(model, date_field)):
        return 0
    return model.objects.filter(**{f"{date_field}__lt": bound}).aggregate(total=Sum(amount_field))["total"] or 0


def _resolve_scope_and_range(params_or_request):
    """
    Returns: (scope, start_dt aware, end_dt aware, title_label)
    GET params supported:
      - scope: day|week|month|year  (default=day)
      - date:  yyyy-mm-dd           (pivot for day/week & default for month/year)
      - month: 1-12                 (optional, for scope=month)
      - year:  yyyy                 (optional, for scope=month/year)
    """
    params = _get_params(params_or_request)
    scope = (params.get("scope") or "day").lower()
    today = timezone.localdate()
    pivot = parse_date(params.get("date") or "") or today

    def at_start(d):
        return timezone.make_aware(dt(d.year, d.month, d.day, 0, 0, 0))

    def at_end(d):
        return timezone.make_aware(dt(d.year, d.month, d.day, 23, 59, 59, 999999))

    if scope == "day":
        start_dt = at_start(pivot)
        end_dt = at_end(pivot)
        title = f"Siku — {pivot.strftime('%d %b %Y')}"

    elif scope == "week":
        start_date = pivot - timedelta(days=pivot.weekday())
        end_date = start_date + timedelta(days=6)
        start_dt = at_start(start_date)
        end_dt = at_end(end_date)
        title = f"Wiki — {start_date.strftime('%d %b %Y')} hadi {end_date.strftime('%d %b %Y')}"

    elif scope == "month":
        year = int(params.get("year") or pivot.year)
        month = int(params.get("month") or pivot.month)
        last_day = calendar.monthrange(year, month)[1]
        start_dt = at_start(dt(year, month, 1).date())
        end_dt = at_end(dt(year, month, last_day).date())
        title = f"Mwezi — {dt(year, month, 1).strftime('%B %Y')}"

    elif scope == "year":
        year = int(params.get("year") or pivot.year)
        start_dt = at_start(dt(year, 1, 1).date())
        end_dt = at_end(dt(year, 12, 31).date())
        title = f"Mwaka — {year}"

    else:
        start_dt = at_start(pivot)
        end_dt = at_end(pivot)
        title = f"Siku — {pivot.strftime('%d %b %Y')}"

    return scope, start_dt, end_dt, title


# ---------- main context builder ----------
def build_finance_report_context(params_or_request):
    """
    Jenga context KAMILI ya General Finance Report (A–E, H, I) + UI helpers.
    Inakubali: request AU params (dict/QueryDict).
    """
    Z = Decimal("0")
    params = _get_params(params_or_request)
    scope, start_dt, end_dt, report_title = _resolve_scope_and_range(params_or_request)

    # --- Table A: Offerings by OfferingCategory ---
    categories_data = []
    for cat in OfferingCategory.objects.all():
        total_amount = (
            cat.offerings.filter(date_given__gte=start_dt.date(), date_given__lte=end_dt.date())
            .aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        categories_data.append({"category": cat, "total_amount": total_amount})
    table_a_total = sum(item["total_amount"] for item in categories_data)

    # --- Table B: Diocesan ---
    diocesan_data = []
    for sc in SpecialContribution.objects.filter(contribution_type="DIOCESAN"):
        total_funds = (
            sc.donation_item_funds.filter(date_given__gte=start_dt.date(), date_given__lte=end_dt.date())
            .aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        diocesan_data.append({"special_contribution": sc, "total_amount": total_funds})
    diocesan_total = sum(item["total_amount"] for item in diocesan_data)
    sum_table_a_b = table_a_total + diocesan_total

    # --- Table C: Jimbo ---
    jimbo_data = []
    for sc in SpecialContribution.objects.filter(contribution_type="JIMBO"):
        total_funds = (
            sc.donation_item_funds.filter(date_given__gte=start_dt.date(), date_given__lte=end_dt.date())
            .aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        jimbo_data.append({"special_contribution": sc, "total_amount": total_funds})
    jimbo_total = sum(item["total_amount"] for item in jimbo_data)
    sum_table_a_b_c = table_a_total + diocesan_total + jimbo_total

    # --- Table D: Fellowship ---
    fellowship_data = []
    for sc in SpecialContribution.objects.filter(contribution_type="FELLOWSHIP"):
        total_funds = (
            sc.donation_item_funds.filter(date_given__gte=start_dt.date(), date_given__lte=end_dt.date())
            .aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        fellowship_data.append({"special_contribution": sc, "total_amount": total_funds})
    fellowship_total = sum(item["total_amount"] for item in fellowship_data)
    sum_table_a_b_c_d = table_a_total + diocesan_total + jimbo_total + fellowship_total

    # --- Table E: Extra stats ---
    total_church_members = ChurchMember.objects.filter(status="Active").count()
    average_offering_per_member = (sum_table_a_b_c_d / total_church_members) if total_church_members > 0 else 0

    # --- Table H: Expenditures by Category ---
    category_expenditures_data = []
    for cat in Category.objects.all():
        total_spent = (
            cat.expenditures.filter(date_taken__gte=start_dt, date_taken__lte=end_dt)
            .aggregate(Sum("expenditure_amount"))["expenditure_amount__sum"]
            or 0
        )
        category_expenditures_data.append({"category": cat, "total_spent": total_spent})
    table_h_total = sum(item["total_spent"] for item in category_expenditures_data)

    # --- Table I: Summary Income/Expense ---
    income_offerings = _sum_between(Offerings, "amount", start_dt.date(), end_dt.date(), "date_given")
    income_donations = _sum_between(DonationItemFund, "amount", start_dt.date(), end_dt.date(), "date_given")

    income_renting = 0
    if _field_exists(FacilityRenting, "amount") and _field_exists(FacilityRenting, "date_rented"):
        income_renting = _sum_between(FacilityRenting, "amount", start_dt.date(), end_dt.date(), "date_rented")

    overall_monthly_income = (income_offerings or 0) + (income_donations or 0) + (income_renting or 0)

    total_monthly_expenses_raw = _sum_between(Expenditure, "expenditure_amount", start_dt, end_dt, "date_taken")
    if scope == "day" and overall_monthly_income == 0:
        total_monthly_expenses = 0
        day_has_income = False
    else:
        total_monthly_expenses = total_monthly_expenses_raw
        day_has_income = True if scope == "day" else None

    prev_income_off = _sum_lt(Offerings, "amount", start_dt.date(), "date_given")
    prev_income_don = _sum_lt(DonationItemFund, "amount", start_dt.date(), "date_given")
    prev_income_rent = 0
    if _field_exists(FacilityRenting, "amount") and _field_exists(FacilityRenting, "date_rented"):
        prev_income_rent = _sum_lt(FacilityRenting, "amount", start_dt.date(), "date_rented")
    prev_expenses = _sum_lt(Expenditure, "expenditure_amount", start_dt, "date_taken")

    previous_balance = (prev_income_off + prev_income_don + prev_income_rent) - prev_expenses
    total_of_prev_plus_income = previous_balance + overall_monthly_income
    net_this_period = overall_monthly_income - total_monthly_expenses
    overall_remaining = previous_balance + net_this_period

    # --- Facility Renting rows for the table (only real rows) ---
    try:
        fr_qs = (
            FacilityRenting.objects
            .select_related("property_rented", "year")
            .filter(
                date_rented__gte=start_dt.date(),
                date_rented__lte=end_dt.date(),
            )
            # ondoa rows zisizo na kiasi/0 ili kuepuka mstari mtupu
            .exclude(amount__isnull=True)
            .filter(amount__gt=0)
            .order_by("date_rented", "id")
        )
    except Exception:
        fr_qs = FacilityRenting.objects.none()

    facility_renting_total = (
        fr_qs.aggregate(total=Sum("amount"))["total"] or 0
    )

    # breakdown ya mapato (Table I)
    income_offerings = income_offerings or 0
    income_donations = income_donations or 0
    income_renting   = income_renting or 0
    income_breakdown = [
        {"label": "Offerings",        "amount": income_offerings},
        {"label": "Donations",        "amount": income_donations},
        {"label": "Facility Renting", "amount": income_renting},
    ]

    # Derived labels
    if scope == "day":
        period_label = start_dt.strftime("%d %b %Y")
        day_date = start_dt.date()
        week_start = week_end = month_name = year = None
    elif scope == "week":
        period_label = f"{start_dt.strftime('%d %b %Y')} – {end_dt.strftime('%d %b %Y')}"
        day_date = None
        week_start = start_dt.date()
        week_end = end_dt.date()
        month_name = None
        year = None
    elif scope == "month":
        period_label = start_dt.strftime("%B %Y")
        day_date = None
        week_start = week_end = None
        month_name = start_dt.strftime("%B")
        year = start_dt.year
    elif scope == "year":
        period_label = str(start_dt.year)
        day_date = None
        week_start = week_end = None
        month_name = None
        year = start_dt.year
    else:
        period_label = f"{start_dt.strftime('%d %b %Y')} – {end_dt.strftime('%d %b %Y')}"
        day_date = None
        week_start = start_dt.date()
        week_end = end_dt.date()
        month_name = None
        year = None

    current_datetime = now()
    current_year = current_datetime.year
    current_month = current_datetime.month

    ctx = {
        # Table A
        "categories_data": categories_data,
        "table_a_total": table_a_total,

        # Table B
        "diocesan_data": diocesan_data,
        "diocesan_total": diocesan_total,
        "sum_table_a_b": sum_table_a_b,

        # Table C
        "jimbo_data": jimbo_data,
        "jimbo_total": jimbo_total,
        "sum_table_a_b_c": sum_table_a_b_c,

        # Table D
        "fellowship_data": fellowship_data,
        "fellowship_total": fellowship_total,
        "sum_table_a_b_c_d": sum_table_a_b_c_d,

        # Table E
        "total_church_members": total_church_members,
        "average_offering_per_member": average_offering_per_member,

        # Table H
        "category_expenditures_data": category_expenditures_data,
        "table_h_total": table_h_total,

        # Table I (summary + breakdown)
        "report_title": f"Table I — Muhtasari wa Mapato & Matumizi: {report_title}",
        "previous_balance": previous_balance,
        "overall_monthly_income": overall_monthly_income,
        "total_of_prev_balance_and_monthly_income": total_of_prev_plus_income,
        "total_monthly_expenses": total_monthly_expenses,
        "total_remained_this_month": net_this_period,
        "overall_total_remained": overall_remaining,

        # --- Income breakdown (for Table I) ---
        "income_offerings": income_offerings,
        "income_donations": income_donations,
        "income_renting":   income_renting,
        "income_breakdown": income_breakdown,

        # Facility Renting (for section/table)
        "fr_qs": fr_qs,
        "facility_renting_total": facility_renting_total,
        "facility_rentings": fr_qs,  # fallback aliases
        "rentings": fr_qs,

        # Extras for partials (filters/headers)
        "report_scope": scope,
        "period_label": period_label,
        "period_start": start_dt,
        "period_end": end_dt,
        "range_start": start_dt,
        "range_end": end_dt,
        "day_date": day_date,
        "week_start": week_start,
        "week_end": week_end,
        "month_name": month_name,
        "year": year,
        "day_has_income": day_has_income,

        # Table J / misc
        "current_datetime": current_datetime,
        "current_year": current_year,
        "current_month": current_month,
    }

    # ---------- UI helpers for filters (avoid .split() in templates) ----------
    ui_months = [
        (1, "January"), (2, "February"), (3, "March"), (4, "April"),
        (5, "May"), (6, "June"), (7, "July"), (8, "August"),
        (9, "September"), (10, "October"), (11, "November"), (12, "December"),
    ]
    ui_scope = scope
    ui_year = int(params.get("year") or start_dt.year)
    ui_month = int(params.get("month") or start_dt.month)
    ui_date = start_dt.date()

    ctx.update({
        "ui_scope": ui_scope,
        "ui_year": ui_year,
        "ui_month": ui_month,
        "ui_months": ui_months,
        "ui_date": ui_date,
    })
    return ctx
