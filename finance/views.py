from __future__ import annotations

# ============ Imports ============
import calendar
from decimal import Decimal
from datetime import datetime as dt, timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import FieldError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.timesince import timesince
from django.utils.timezone import make_aware, now
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, UpdateView, DeleteView, ListView

# Utils (charts + notifications)
from .utils import (
    get_offerings_data,
    get_special_contributions_data,
    get_asset_finance_data,
    notify_roles,
)

# Forms
from .forms import (
    ExpenditureRequestForm,
    ChairDecisionForm,
    OfferingsForm,
    FacilityRentingForm,
    SpecialContributionForm,
    DonationItemFundForm,
    PledgeForm,
    ExpenditureForm,
    CategoryForm,
    OfferingCategoryForm,
)

# Models
from .models import (
    ExpenditureRequest,
    FinanceApprovalLog,
    Offerings,
    OfferingCategory,
    FacilityRenting,
    SpecialContribution,
    DonationItemFund,
    Pledge,
    Expenditure,
    Category,
)

from settings.models import Year
from members.models import ChurchMember
from properties.models import ChurchAsset


# ============ Global auth URLs ============
LOGIN_URL = getattr(settings, "LOGIN_URL", "/accounts/login/")
NO_ACCESS_URL = "/finance/no-access/"


# ============ FINANCE ACCESS GATE ============
_ALLOWED_GROUPS = {
    "Accountant",
    "Treasurer",
    "Parish Treasurer",
    "Secretary",
    "Chairperson",
    "Pastor",
}

_ALLOWED_USER_TYPES = {
    "ADMIN",
    "ACCOUNTANT",
    "TREASURER",
    "PARISH_TREASURER",
    "FINANCE_SECRETARY",
    "FINANCE_MANAGER",
    "SECRETARY",
    "CHAIRPERSON",
    "PASTOR",
}

_EDITOR_USER_TYPES = {
    "ADMIN",
    "ACCOUNTANT",
    "TREASURER",
    "PARISH_TREASURER",
    "FINANCE_SECRETARY",
    "FINANCE_MANAGER",
}


def _normalized_user_type(user) -> str:
    raw = getattr(user, "user_type", "") or ""
    return raw.strip().upper().replace(" ", "_")


def _is_finance_chair(user) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False

    if getattr(user, "is_superuser", False):
        return True

    role = _normalized_user_type(user)
    if role == "FINANCE_CHAIR":
        return True

    try:
        return user.groups.filter(name__in=["Finance Chair", "FINANCE_CHAIR"]).exists()
    except Exception:
        return False


def has_finance_access(user):
    """
    Ruhusa kwa watumiaji wa kifedha (kuona finance kubwa):
    - superuser
    - user_type iliyo kwenye _ALLOWED_USER_TYPES
    - au yuko kwenye moja ya _ALLOWED_GROUPS
    """
    if not getattr(user, "is_authenticated", False):
        return False

    if getattr(user, "is_superuser", False):
        return True

    ut = _normalized_user_type(user)
    if ut in _ALLOWED_USER_TYPES:
        return True

    try:
        return user.groups.filter(name__in=_ALLOWED_GROUPS).exists()
    except Exception:
        return False


def has_finance_edit_permission(user):
    """
    Ruhusa ya KUHARIRI/KU-CREATE/KU-DELETE.
    FINANCE_CHAIR haruhusiwi hapa.
    """
    if not getattr(user, "is_authenticated", False):
        return False

    if getattr(user, "is_superuser", False):
        return True

    ut = _normalized_user_type(user)
    if ut in _EDITOR_USER_TYPES:
        return True

    try:
        return user.groups.filter(
            name__in=["Accountant", "Treasurer", "Parish Treasurer"]
        ).exists()
    except Exception:
        return False


def is_admin_or_superuser(user):
    return has_finance_access(user)


def finance_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(LOGIN_URL)
        if not has_finance_access(request.user):
            return redirect("finance_no_access")
        return view_func(request, *args, **kwargs)

    return _wrapped


def finance_editor_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(LOGIN_URL)
        if not has_finance_edit_permission(request.user):
            return redirect("finance_no_access")
        return view_func(request, *args, **kwargs)

    return _wrapped


finance_gate = finance_required


try:
    from .decorators import finance_chair_required, parish_treasurer_required
except Exception:  # noqa: E722

    def finance_chair_required(view_func):
        @login_required(login_url=LOGIN_URL)
        def _wrapped(request, *args, **kwargs):
            if _is_finance_chair(request.user):
                return view_func(request, *args, **kwargs)
            return (
                redirect("finance_no_access")
                if request.user.is_authenticated
                else redirect(LOGIN_URL)
            )

        return _wrapped

    def parish_treasurer_required(view_func):
        @login_required(login_url=LOGIN_URL)
        def _wrapped(request, *args, **kwargs):
            role = _normalized_user_type(request.user)
            allowed_group_names = ["Parish Treasurer", "Treasurer", "Accountant"]
            ok = request.user.is_authenticated and (
                role in {"PARISH_TREASURER", "TREASURER", "ACCOUNTANT"}
                or request.user.groups.filter(name__in=allowed_group_names).exists()
            )
            if ok:
                return view_func(request, *args, **kwargs)
            return (
                redirect("finance_no_access")
                if request.user.is_authenticated
                else redirect(LOGIN_URL)
            )

        return _wrapped


# ============ Diagnostics & No-access ============
@login_required(login_url=LOGIN_URL)
def finance_whoami(request):
    return JsonResponse(
        {
            "user": request.user.username,
            "is_superuser": bool(getattr(request.user, "is_superuser", False)),
            "user_type": (getattr(request.user, "user_type", "") or ""),
            "groups": list(request.user.groups.values_list("name", flat=True)),
            "has_finance_access": has_finance_access(request.user),
            "has_finance_edit_permission": has_finance_edit_permission(request.user),
        }
    )


@login_required(login_url=LOGIN_URL)
def finance_no_access(request):
    return render(request, "finance/no_access.html", status=200)


# ============ Period resolver ============
def _resolve_scope_and_range(request):
    """
    Returns: scope, start_dt (aware), end_dt (aware), title_label
    GET:
      scope: day|week|month|year (default=day)
      date : yyyy-mm-dd (pivot)
      month: 1-12 (for scope=month)
      year : yyyy  (for scope=month/year)
    """
    scope = (request.GET.get("scope") or "day").lower()
    today = timezone.localdate()
    pivot = parse_date(request.GET.get("date") or "") or today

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
        title = (
            f"Wiki — {start_date.strftime('%d %b %Y')} hadi {end_date.strftime('%d %b %Y')}"
        )
    elif scope == "month":
        year = int(request.GET.get("year") or pivot.year)
        month = int(request.GET.get("month") or pivot.month)
        last_day = calendar.monthrange(year, month)[1]
        start_dt = at_start(dt(year, month, 1).date())
        end_dt = at_end(dt(year, month, last_day).date())
        title = f"Mwezi — {dt(year, month, 1).strftime('%B %Y')}"
    elif scope == "year":
        year = int(request.GET.get("year") or pivot.year)
        start_dt = at_start(dt(year, 1, 1).date())
        end_dt = at_end(dt(year, 12, 31).date())
        title = f"Mwaka — {year}"
    else:
        start_dt = at_start(pivot)
        end_dt = at_end(pivot)
        title = f"Siku — {pivot.strftime('%d %b %Y')}"

    return scope, start_dt, end_dt, title


# ============ Helpers ============
def _field_exists(model, name: str) -> bool:
    try:
        model._meta.get_field(name)
        return True
    except Exception:
        return False


def _sum_between(model, amount_field: str, start, end, date_field: str):
    if not (
        model and _field_exists(model, amount_field) and _field_exists(model, date_field)
    ):
        return 0
    return (
        model.objects.filter(
            **{f"{date_field}__gte": start, f"{date_field}__lte": end}
        ).aggregate(total=Sum(amount_field))["total"]
        or 0
    )


def _sum_lt(model, amount_field: str, bound, date_field: str):
    if not (
        model and _field_exists(model, amount_field) and _field_exists(model, date_field)
    ):
        return 0
    return (
        model.objects.filter(**{f"{date_field}__lt": bound}).aggregate(
            total=Sum(amount_field)
        )["total"]
        or 0
    )


def _safe_select_related(qs, *fields):
    valid_fields = []
    for field in fields:
        try:
            qs.model._meta.get_field(field)
            valid_fields.append(field)
        except Exception:
            continue
    return qs.select_related(*valid_fields) if valid_fields else qs


def _create_expenditure_from_request(obj: ExpenditureRequest, actor=None):
    if obj.status != ExpenditureRequest.STATUS_APPROVED or obj.expenditure_created:
        return None

    current_year = (
        Year.objects.filter(is_current=True).first()
        or Year.objects.order_by("-year").first()
    )
    if not current_year:
        return None

    approved_dt = obj.approved_at or timezone.now()
    month_name = approved_dt.strftime("%B")

    default_category, _ = Category.objects.get_or_create(
        name="Uncategorized",
        defaults={
            "description": "Auto-created category for approved expenditure requests.",
        },
    )

    exp = Expenditure.objects.create(
        year=current_year,
        month=month_name,
        date_taken=approved_dt,
        expenditure_amount=obj.amount,
        expenditure_purpose=obj.purpose,
        category=default_category,
        request=obj,
    )

    obj.expenditure_created = True
    obj.save(update_fields=["expenditure_created"])

    FinanceApprovalLog.objects.create(
        request=obj,
        action=FinanceApprovalLog.ACTION_RELEASE,
        actor=actor,
        note=f"Auto-created expenditure #{exp.pk} from approval.",
    )

    return exp


# ============ Report Context Builder ============
def build_finance_report_context(request):
    scope, start_dt, end_dt, report_title = _resolve_scope_and_range(request)

    # ---------------- Table A: Offerings by Category ----------------
    categories_data = []
    offering_categories = OfferingCategory.objects.all().order_by("name")

    for cat in offering_categories:
        total_amount = (
            cat.offerings.filter(
                date_given__gte=start_dt.date(),
                date_given__lte=end_dt.date(),
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        categories_data.append(
            {
                "category": cat,
                "total_amount": total_amount,
            }
        )

    table_a_total = sum(item["total_amount"] for item in categories_data)

    # ---------------- Table B/C/D: Special Contributions ----------------
    def _sum_sc(kind):
        data = []
        qs = SpecialContribution.objects.filter(contribution_type=kind).order_by("name")
        for sc in qs:
            total_funds = (
                sc.donation_item_funds.filter(
                    date_given__gte=start_dt.date(),
                    date_given__lte=end_dt.date(),
                ).aggregate(Sum("amount"))["amount__sum"]
                or 0
            )
            data.append(
                {
                    "special_contribution": sc,
                    "total_amount": total_funds,
                }
            )
        return data, sum(x["total_amount"] for x in data)

    diocesan_data, diocesan_total = _sum_sc("DIOCESAN")
    jimbo_data, jimbo_total = _sum_sc("JIMBO")
    fellowship_data, fellowship_total = _sum_sc("FELLOWSHIP")

    sum_table_a_b = table_a_total + diocesan_total
    sum_table_a_b_c = sum_table_a_b + jimbo_total
    sum_table_a_b_c_d = sum_table_a_b_c + fellowship_total

    # ---------------- NEW: Pledges Section ----------------
    pledges_qs = Pledge.objects.all()
    pledges_qs = _safe_select_related(pledges_qs, "member", "year")

    if _field_exists(Pledge, "date_given"):
        pledges_qs = pledges_qs.filter(
            date_given__gte=start_dt.date(),
            date_given__lte=end_dt.date(),
        ).order_by("-date_given", "-id")
    else:
        pledges_qs = pledges_qs.order_by("-id")

    pledges_total = (
        pledges_qs.aggregate(total=Sum("pledge_amount"))["total"] or Decimal("0")
        if _field_exists(Pledge, "pledge_amount")
        else Decimal("0")
    )
    pledges_construction_total = (
        pledges_qs.aggregate(total=Sum("pledge_for_construction"))["total"] or Decimal("0")
        if _field_exists(Pledge, "pledge_for_construction")
        else Decimal("0")
    )
    pledges_reduced_total = (
        pledges_qs.aggregate(total=Sum("reduced_amount"))["total"] or Decimal("0")
        if _field_exists(Pledge, "reduced_amount")
        else Decimal("0")
    )
    pledges_remaining_total = (
        pledges_qs.aggregate(total=Sum("remaining_amount"))["total"] or Decimal("0")
        if _field_exists(Pledge, "remaining_amount")
        else Decimal("0")
    )
    pledges_overall_total = pledges_total + pledges_construction_total

    for pledge in pledges_qs:
        total_amt = getattr(pledge, "pledge_amount", None) or Decimal("0")
        reduced_amt = getattr(pledge, "reduced_amount", None) or Decimal("0")
        remaining_attr = getattr(pledge, "remaining_amount", None)
        pledge.remaining_display = (
            remaining_attr if remaining_attr is not None
            else max(Decimal("0"), total_amt - reduced_amt)
        )

    # ---------------- Table E: Extra stats ----------------
    total_church_members = ChurchMember.objects.filter(status="Active").count()
    average_offering_per_member = (
        sum_table_a_b_c_d / total_church_members if total_church_members > 0 else 0
    )

    # ---------------- Table H: Expenditures by Category ----------------
    category_expenditures_data = []
    all_expenditure_categories = Category.objects.all().order_by("name")

    for cat in all_expenditure_categories:
        total_spent = (
            cat.expenditures.filter(
                date_taken__gte=start_dt,
                date_taken__lte=end_dt,
            ).aggregate(Sum("expenditure_amount"))["expenditure_amount__sum"]
            or 0
        )
        category_expenditures_data.append(
            {
                "category": cat,
                "total_spent": total_spent,
            }
        )

    table_h_total = sum(item["total_spent"] for item in category_expenditures_data)

    # ---------------- NEW: Facility Renting Section ----------------
    fr_qs = FacilityRenting.objects.all()
    fr_qs = _safe_select_related(fr_qs, "property_rented", "property", "asset", "church_asset")

    if _field_exists(FacilityRenting, "date_rented"):
        fr_qs = fr_qs.filter(
            date_rented__gte=start_dt.date(),
            date_rented__lte=end_dt.date(),
        ).order_by("-date_rented", "-id")
    elif _field_exists(FacilityRenting, "date_given"):
        fr_qs = fr_qs.filter(
            date_given__gte=start_dt.date(),
            date_given__lte=end_dt.date(),
        ).order_by("-date_given", "-id")
    elif _field_exists(FacilityRenting, "created_at"):
        fr_qs = fr_qs.filter(
            created_at__gte=start_dt,
            created_at__lte=end_dt,
        ).order_by("-created_at", "-id")
    else:
        fr_qs = fr_qs.order_by("-id")

    facility_renting_total = (
        fr_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")
        if _field_exists(FacilityRenting, "amount")
        else Decimal("0")
    )

    # ---------------- Table I/J: Summary Income/Expense ----------------
    income_offerings = _sum_between(
        Offerings, "amount", start_dt.date(), end_dt.date(), "date_given"
    )
    income_donations = _sum_between(
        DonationItemFund, "amount", start_dt.date(), end_dt.date(), "date_given"
    )
    income_renting = facility_renting_total

    overall_monthly_income = (
        (income_offerings or 0)
        + (income_donations or 0)
        + (income_renting or 0)
    )

    total_monthly_expenses = _sum_between(
        Expenditure, "expenditure_amount", start_dt, end_dt, "date_taken"
    )

    prev_income_off = _sum_lt(Offerings, "amount", start_dt.date(), "date_given")
    prev_income_don = _sum_lt(
        DonationItemFund, "amount", start_dt.date(), "date_given"
    )
    prev_income_rent = (
        _sum_lt(FacilityRenting, "amount", start_dt.date(), "date_rented")
        if (
            _field_exists(FacilityRenting, "amount")
            and _field_exists(FacilityRenting, "date_rented")
        )
        else 0
    )
    prev_expenses = _sum_lt(
        Expenditure, "expenditure_amount", start_dt, "date_taken"
    )

    previous_balance = (
        prev_income_off + prev_income_don + prev_income_rent - prev_expenses
    )
    net_this_period = overall_monthly_income - total_monthly_expenses
    overall_remaining = previous_balance + net_this_period

    # ---------------- Labels ----------------
    if scope == "day":
        period_label = start_dt.strftime("%d %b %Y")
    elif scope == "week":
        period_label = f"{start_dt.strftime('%d %b %Y')} – {end_dt.strftime('%d %b %Y')}"
    elif scope == "month":
        period_label = start_dt.strftime("%B %Y")
    elif scope == "year":
        period_label = str(start_dt.year)
    else:
        period_label = f"{start_dt.strftime('%d %b %Y')} – {end_dt.strftime('%d %b %Y')}"

    current_datetime = now()
    months_choices = [(i, calendar.month_name[i]) for i in range(1, 13)]

    # ---------------- Modern summary cards ----------------
    summary_cards = [
        {
            "title": "Offerings",
            "value": table_a_total,
            "icon": "💰",
            "theme": "blue",
            "subtitle": "Total offerings in selected period",
        },
        {
            "title": "Special Contributions",
            "value": sum_table_a_b_c_d - table_a_total,
            "icon": "🏦",
            "theme": "purple",
            "subtitle": "Diocesan, Jimbo and Fellowship",
        },
        {
            "title": "Pledges",
            "value": pledges_overall_total,
            "icon": "🙏",
            "theme": "amber",
            "subtitle": "Pledges plus construction support",
        },
        {
            "title": "Facility Renting",
            "value": facility_renting_total,
            "icon": "🏠",
            "theme": "green",
            "subtitle": "Renting income in selected period",
        },
        {
            "title": "Expenditure",
            "value": total_monthly_expenses,
            "icon": "💸",
            "theme": "red",
            "subtitle": "Total expenses in selected period",
        },
        {
            "title": "Net Balance",
            "value": overall_remaining,
            "icon": "🧮",
            "theme": "dark",
            "subtitle": "Closing balance for selected period",
        },
    ]

    ctx = {
        # A
        "categories_data": categories_data,
        "table_a_total": table_a_total,

        # B/C/D
        "diocesan_data": diocesan_data,
        "diocesan_total": diocesan_total,
        "sum_table_a_b": sum_table_a_b,
        "jimbo_data": jimbo_data,
        "jimbo_total": jimbo_total,
        "sum_table_a_b_c": sum_table_a_b_c,
        "fellowship_data": fellowship_data,
        "fellowship_total": fellowship_total,
        "sum_table_a_b_c_d": sum_table_a_b_c_d,

        # NEW: Pledges
        "pledges_qs": pledges_qs,
        "pledges": pledges_qs,
        "pledges_count": pledges_qs.count(),
        "pledges_total": pledges_total,
        "pledges_construction_total": pledges_construction_total,
        "pledges_reduced_total": pledges_reduced_total,
        "pledges_remaining_total": pledges_remaining_total,
        "pledges_overall_total": pledges_overall_total,

        # E
        "total_church_members": total_church_members,
        "average_offering_per_member": average_offering_per_member,

        # H
        "category_expenditures_data": category_expenditures_data,
        "table_h_total": table_h_total,

        # NEW: Facility renting
        "fr_qs": fr_qs,
        "facility_rentings": fr_qs,
        "rentings": fr_qs,
        "facility_renting_total": facility_renting_total,

        # I/J
        "report_title": f"Table I — Muhtasari wa Mapato & Matumizi: {report_title}",
        "previous_balance": previous_balance,
        "overall_monthly_income": overall_monthly_income,
        "total_monthly_expenses": total_monthly_expenses,
        "total_remained_this_month": net_this_period,
        "overall_total_remained": overall_remaining,

        # modern helpers
        "summary_cards": summary_cards,
        "report_generated_at": current_datetime,
        "report_generated_date": current_datetime.date(),
        "report_generated_time": current_datetime.strftime("%H:%M"),
        "income_total_all": (
            (table_a_total or 0)
            + (diocesan_total or 0)
            + (jimbo_total or 0)
            + (fellowship_total or 0)
            + (facility_renting_total or 0)
            + (pledges_overall_total or 0)
        ),

        # extras
        "report_scope": scope,
        "period_label": period_label,
        "range_start": start_dt,
        "range_end": end_dt,
        "months_choices": months_choices,
        "selected_month": start_dt.month,
        "selected_year": start_dt.year,
        "current_datetime": current_datetime,
        "current_year": current_datetime.year,
        "current_month": current_datetime.month,
        "day_has_income": None,
    }
    return ctx


# ============ Dashboard / Home ============
@finance_gate
def finance_home(request):
    context = {
        "offerings_data": get_offerings_data(),
        "special_contributions_data": get_special_contributions_data(),
        "asset_finance_data": get_asset_finance_data(),
    }
    return render(request, "finance/finance_home.html", context)


# ============ Offerings CRUD ============
class AdminOrSuperuserRequiredMixin(UserPassesTestMixin):
    """
    Mtu yeyote mwenye finance access – inafaa kwa LIST views.
    """

    login_url = LOGIN_URL

    def test_func(self):
        return has_finance_access(self.request.user)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            return redirect("finance_no_access")
        return redirect(LOGIN_URL)


class FinanceEditorRequiredMixin(UserPassesTestMixin):
    """
    Mixin kwa CBV za KUHARIRI (create/update/delete).
    """

    login_url = LOGIN_URL

    def test_func(self):
        return has_finance_edit_permission(self.request.user)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            return redirect("finance_no_access")
        return redirect(LOGIN_URL)


class OfferingsCreateByCategoryView(
    LoginRequiredMixin, FinanceEditorRequiredMixin, CreateView
):
    model = Offerings
    form_class = OfferingsForm
    template_name = "finance/offering_form.html"
    success_url = reverse_lazy("offering_category_list")
    login_url = LOGIN_URL

    def dispatch(self, request, *args, **kwargs):
        self.cat_pk = kwargs.get("cat_pk")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        category = get_object_or_404(OfferingCategory, pk=self.cat_pk)
        form.instance.offering_category = category
        response = super().form_valid(form)
        messages.success(
            self.request, f"✅ Offering created in category: {category.name}"
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["chosen_category"] = get_object_or_404(
            OfferingCategory, pk=self.cat_pk
        )
        return context


class OfferingsUpdateByCategoryView(
    LoginRequiredMixin, FinanceEditorRequiredMixin, UpdateView
):
    model = Offerings
    form_class = OfferingsForm
    template_name = "finance/offering_form.html"
    success_url = reverse_lazy("offering_category_list")
    login_url = LOGIN_URL

    def dispatch(self, request, *args, **kwargs):
        self.cat_pk = kwargs.get("cat_pk")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        chosen_category = get_object_or_404(OfferingCategory, pk=self.cat_pk)
        offering = form.save(commit=False)
        offering.offering_category = chosen_category
        offering.date_updated = now()
        offering.save()
        messages.success(
            self.request,
            f"✅ Offering record updated in category {chosen_category.name}!",
        )
        return super().form_valid(form)


class OfferingsDeleteView(
    LoginRequiredMixin, FinanceEditorRequiredMixin, DeleteView
):
    model = Offerings
    template_name = "finance/offerings_confirm_delete.html"
    success_url = reverse_lazy("offerings_list")
    login_url = LOGIN_URL

    def delete(self, request, *args, **kwargs):
        messages.success(request, "✅ Offering record deleted successfully.")
        return super().delete(request, *args, **kwargs)


class OfferingsListView(LoginRequiredMixin, AdminOrSuperuserRequiredMixin, ListView):
    model = Offerings
    template_name = "finance/offerings_list.html"
    context_object_name = "offerings"
    ordering = ["-date_given"]
    login_url = LOGIN_URL

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        offerings_qs = Offerings.objects.all().order_by("-date_given")
        context["offerings"] = offerings_qs
        context["years"] = Year.objects.all()
        context["collected_by_members"] = ChurchMember.objects.filter(status="Active")
        context["recorded_by_leaders"] = ChurchMember.objects.filter(
            leader__isnull=False, status="Active"
        )
        context["all_offering_categories"] = OfferingCategory.objects.all()
        context["total_offerings"] = (
            offerings_qs.aggregate(Sum("amount"))["amount__sum"] or 0
        )

        for offering in context["offerings"]:
            offering.time_since_created = timesince(offering.date_created, now())
            offering.time_since_updated = timesince(offering.date_updated, now())

        return context


# ============ Facility Renting CRUD ============
@finance_editor_required
def facility_renting_create(request):
    if request.method == "POST":
        form = FacilityRentingForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Facility renting record created successfully.")
            return redirect("facility_renting_list")
        messages.error(
            request, "❌ Failed to create record. Please check the form fields."
        )
    else:
        form = FacilityRentingForm()

    context = {
        "form": form,
        "title": "Create Facility Renting",
        "submit_text": "Create Record",
    }
    return render(request, "finance/facility_renting_form.html", context)


@finance_editor_required
def facility_renting_update(request, pk):
    renting = get_object_or_404(FacilityRenting, pk=pk)

    if request.method == "POST":
        form = FacilityRentingForm(request.POST, instance=renting)
        if form.is_valid():
            form.save()
            messages.success(
                request, "✅ Facility renting record updated successfully."
            )
            return redirect("facility_renting_list")
        messages.error(
            request, "❌ Failed to update record. Please check the form fields."
        )
    else:
        form = FacilityRentingForm(instance=renting)

    context = {
        "form": form,
        "title": "Update Facility Renting",
        "submit_text": "Update Record",
        "renting": renting,
    }
    return render(request, "finance/facility_renting_form.html", context)


@finance_gate
def facility_renting_list(request):
    rentings = FacilityRenting.objects.all().order_by("-date_rented")
    years = Year.objects.all().order_by("-year")
    properties = ChurchAsset.objects.filter(
        asset_type__in=["Building", "Electronics", "Equipment", "Vehicle"]
    )

    context = {
        "rentings": rentings,
        "years": years,
        "properties": properties,
        "title": "Facility Rentings",
    }
    return render(request, "finance/facility_renting_list.html", context)


@finance_editor_required
def facility_renting_delete(request, pk):
    renting = get_object_or_404(FacilityRenting, pk=pk)

    if request.method == "POST":
        renting.delete()
        messages.success(request, "✅ Facility renting deleted successfully!")
        return redirect("facility_renting_list")

    return render(
        request, "finance/facility_renting_delete.html", {"renting": renting}
    )


# ============ Special Contribution CRUD ============
@finance_editor_required
def special_contribution_form(request, pk=None):
    contribution = get_object_or_404(SpecialContribution, pk=pk) if pk else None
    form = SpecialContributionForm(request.POST or None, instance=contribution)

    is_update = pk is not None
    title = (
        "✏️ Update Special Contribution"
        if is_update
        else "➕ Add Special Contribution"
    )

    if request.method == "POST":
        if form.is_valid():
            obj = form.save()
            messages.success(request, "✅ Special contribution saved successfully.")

            if "save_add_donor" in request.POST:
                return redirect("donation_item_fund_create", contribution_id=obj.pk)

            if "save_view_donors" in request.POST:
                return redirect("donation_item_fund_list", contribution_id=obj.pk)

            return redirect("special_contribution_list")

        messages.error(request, "⚠️ Please correct the highlighted errors below.")

    return render(
        request,
        "finance/special_contribution_form.html",
        {
            "form": form,
            "title": title,
            "is_update": is_update,
            "contribution": contribution,
        },
    )


@finance_editor_required
def special_contribution_delete(request, pk):
    contribution = get_object_or_404(SpecialContribution, pk=pk)

    if request.method == "POST":
        contribution.delete()
        messages.success(request, "🗑️ Special contribution deleted successfully!")
        return redirect("special_contribution_list")

    return render(
        request,
        "finance/special_contribution_delete.html",
        {"contribution": contribution},
    )


@finance_gate
def special_contribution_list(request):
    selected_type = request.GET.get("type", "ALL").upper()
    q_name = (request.GET.get("name") or "").strip()

    qs = SpecialContribution.objects.all().order_by("name")

    if selected_type != "ALL":
        qs = qs.filter(contribution_type=selected_type)

    if q_name:
        qs = qs.filter(Q(name__icontains=q_name) | Q(description__icontains=q_name))

    qs = qs.annotate(total_amount=Sum("donation_item_funds__amount"))

    diocesan_contribs = qs.filter(contribution_type="DIOCESAN")
    jimbo_contribs = qs.filter(contribution_type="JIMBO")
    fellowship_contribs = qs.filter(contribution_type="FELLOWSHIP")

    total_diocesan = (
        diocesan_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    )
    total_jimbo = (
        jimbo_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    )
    total_fellowship = (
        fellowship_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    )
    total_all = total_diocesan + total_jimbo + total_fellowship

    ctx = {
        "selected_type": selected_type,
        "q_name": q_name,
        "diocesan_contribs": diocesan_contribs,
        "jimbo_contribs": jimbo_contribs,
        "fellowship_contribs": fellowship_contribs,
        "total_diocesan": total_diocesan,
        "total_jimbo": total_jimbo,
        "total_fellowship": total_fellowship,
        "total_all": total_all,
    }
    return render(request, "finance/special_contribution_list.html", ctx)


# ============ DonationItemFund (Donors) CRUD ============
@finance_editor_required
@transaction.atomic
def donation_item_fund_form(request, contribution_id, pk=None):
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)

    instance = None
    if pk is not None:
        instance = get_object_or_404(
            DonationItemFund,
            pk=pk,
            contribution_type=contribution,
        )

    next_url = request.GET.get("next") or request.POST.get("next")

    if request.method == "POST":
        form = DonationItemFundForm(request.POST, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.contribution_type = contribution
            obj.save()

            action = "updated" if instance else "created"
            messages.success(request, f"✅ Donor {action} successfully.")

            if next_url:
                return redirect(next_url)

            if "save_add_another" in request.POST:
                return redirect(
                    "donation_item_fund_create", contribution_id=contribution.pk
                )

            return redirect("donation_item_fund_list", contribution_id=contribution.pk)
        else:
            messages.error(request, "⚠️ Please correct the highlighted errors.")
    else:
        initial = {}
        if instance is None:
            initial.setdefault("date_given", timezone.now().date())
            initial.setdefault("period", timezone.now().strftime("%B %Y"))
        form = DonationItemFundForm(instance=instance, initial=initial)

    return render(
        request,
        "finance/donation_item_fund_form.html",
        {
            "form": form,
            "contribution": contribution,
            "is_update": pk is not None,
            "title": ("Edit Donor" if pk else "Add Donor"),
            "next": next_url,
        },
    )


@finance_gate
def donation_item_fund_list(request, contribution_id):
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)

    donation_items = (
        DonationItemFund.objects.filter(contribution_type=contribution)
        .select_related("member", "year", "contribution_type")
        .order_by("-date_given", "-created_at", "-id")
    )

    selected_year = request.GET.get("year")
    if selected_year:
        donation_items = donation_items.filter(year__year=selected_year)

    total_amount = donation_items.aggregate(total=Sum("amount"))["total"] or 0

    years = Year.objects.all().order_by("-year")
    current_year = Year.objects.filter(is_current=True).first()

    context = {
        "contribution": contribution,
        "donation_items": donation_items,
        "donors": donation_items,
        "total_amount": total_amount,
        "years": years,
        "current_year": current_year.year if current_year else None,
        "selected_year": selected_year,
        "title": f"Manage Donors — {contribution.name}",
    }
    return render(request, "finance/donation_item_fund_list.html", context)


@finance_editor_required
def donation_item_fund_delete(request, contribution_id, pk):
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)
    donation_item_fund = get_object_or_404(
        DonationItemFund, pk=pk, contribution_type=contribution
    )

    if request.method == "POST":
        donation_item_fund.delete()
        messages.success(request, "🗑️ Donation Item Fund deleted successfully!")
        return redirect("donation_item_fund_list", contribution_id=contribution.id)

    return render(
        request,
        "finance/donation_item_fund_delete.html",
        {"donation_item_fund": donation_item_fund, "contribution": contribution},
    )


# ============ Pledges ============
@finance_editor_required
def pledge_create_view(request, pk=None):
    if pk:
        pledge_instance = get_object_or_404(Pledge, pk=pk)
        success_message = "🎉 Pledge successfully updated!"
    else:
        pledge_instance = None
        success_message = "🎉 Pledge successfully recorded!"

    if request.method == "POST":
        form = PledgeForm(request.POST, instance=pledge_instance)
        if form.is_valid():
            saved_pledge = form.save()
            messages.success(request, success_message)
            if pk:
                return redirect("pledge_update", pk=saved_pledge.pk)
            return redirect("pledge_create")
        messages.error(request, "⚠️ Please correct the errors below.")
    else:
        form = PledgeForm(instance=pledge_instance)

    return render(request, "finance/pledge_form.html", {"form": form})


@finance_gate
def pledge_list_view(request):
    qs = Pledge.objects.all().order_by("-date_given")

    q_member = (request.GET.get("member") or "").strip()
    q_env = (request.GET.get("envelope") or "").strip()
    q_year = (request.GET.get("year") or "").strip()
    q_month = (request.GET.get("month") or "").strip()
    q_from = (request.GET.get("from_date") or "").strip()
    q_to = (request.GET.get("to_date") or "").strip()

    if q_env:
        try:
            qs = qs.filter(envelope_number__icontains=q_env)
        except FieldError:
            pass

    if q_year:
        try:
            qs = qs.filter(year=str(q_year))
        except FieldError:
            pass

    if q_month and q_month.lower() not in ("all", "all months"):
        try:
            qs = qs.filter(month__icontains=q_month)
        except FieldError:
            pass

    if q_member:
        try:
            qs = qs.filter(
                Q(member__full_name__icontains=q_member)
                | Q(member__phone_number__icontains=q_member)
                | Q(member__address__icontains=q_member)
            )
        except FieldError:
            try:
                qs = qs.filter(member_display__icontains=q_member)
            except FieldError:
                pass

    def _parse_date(s):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return dt.strptime(s, fmt).date()
            except Exception:
                continue
        return None

    d_from = _parse_date(q_from) if q_from else None
    d_to = _parse_date(q_to) if q_to else None

    if d_from:
        try:
            qs = qs.filter(date_given__gte=d_from)
        except FieldError:
            pass

    if d_to:
        try:
            qs = qs.filter(date_given__lte=d_to)
        except FieldError:
            pass

    totals = qs.aggregate(
        total_pledge=Sum("pledge_amount"),
        total_construction=Sum("pledge_for_construction"),
    )
    total_pledge = totals.get("total_pledge") or Decimal("0")
    total_construction = totals.get("total_construction") or Decimal("0")
    overall_total = total_pledge + total_construction

    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    for p in page_obj.object_list:
        total = getattr(p, "pledge_amount", None) or Decimal("0")
        red = getattr(p, "reduced_amount", None) or Decimal("0")
        rem_attr = getattr(p, "remaining_amount", None)
        p.remaining_display = (
            rem_attr if rem_attr is not None else max(Decimal("0"), total - red)
        )

    context = {
        "pledges": page_obj.object_list,
        "page_obj": page_obj,
        "q_member": q_member,
        "q_env": q_env,
        "selected_year": q_year,
        "selected_month": q_month,
        "from_date": q_from,
        "to_date": q_to,
        "total_pledge": total_pledge,
        "total_construction": total_construction,
        "overall_total": overall_total,
    }
    return render(request, "finance/pledge_list.html", context)


@finance_editor_required
def pledge_delete_view(request, pk):
    pledge_obj = get_object_or_404(Pledge, pk=pk)

    if request.method == "POST":
        pledge_obj.delete()
        messages.success(request, "✅ Pledge successfully deleted!")
        return redirect("pledge_list")

    return render(
        request, "finance/pledge_confirm_delete.html", {"pledge": pledge_obj}
    )


@require_POST
@finance_editor_required
def pledge_reduce(request, pk):
    pledge = get_object_or_404(Pledge, pk=pk)

    next_url = (
        request.POST.get("next")
        or request.META.get("HTTP_REFERER")
        or "pledge_list"
    )

    raw = (request.POST.get("reduction_amount") or "").strip().replace(",", ".")
    try:
        amt = Decimal(raw or "0")
    except Exception:
        amt = Decimal("0")

    if amt <= 0:
        messages.error(request, "Kiasi cha kupunguza lazima kiwe zaidi ya sifuri.")
        return redirect(next_url)

    total = pledge.pledge_amount or Decimal("0")
    reduced = pledge.reduced_amount or Decimal("0")
    remaining_before = max(Decimal("0"), total - reduced)

    if remaining_before <= 0:
        messages.warning(request, "Ahadi hii tayari imekamilika, hakuna salio tena.")
        return redirect(next_url)

    if amt > remaining_before:
        amt = remaining_before
        messages.warning(request, "Kiasi kimepunguzwa hadi salio lililosalia.")

    pledge.reduced_amount = reduced + amt
    pledge.save()

    messages.success(request, f"Punguzo la {amt:,.2f} limehifadhiwa.")
    return redirect(next_url)


# ============ Expenditures + Categories ============
@finance_gate
def category_expenditure_list(request, category_pk):
    category = get_object_or_404(Category, pk=category_pk)

    year_filter = request.GET.get("year", "")
    month_filter = request.GET.get("month", "")
    purpose_filter = request.GET.get("purpose", "")
    from_date_str = request.GET.get("from_date", "")
    to_date_str = request.GET.get("to_date", "")

    expenditures_qs = category.expenditures.all()

    if not year_filter:
        current_year = now().year
        year_filter = str(current_year)

    if year_filter:
        try:
            expenditures_qs = expenditures_qs.filter(year__year=year_filter)
        except Exception:
            pass

    if month_filter:
        expenditures_qs = expenditures_qs.filter(month=month_filter)

    if purpose_filter:
        expenditures_qs = expenditures_qs.filter(
            expenditure_purpose__icontains=purpose_filter
        )

    if from_date_str:
        parsed_from = parse_date(from_date_str)
        if parsed_from:
            from_dt_aware = make_aware(
                dt(parsed_from.year, parsed_from.month, parsed_from.day)
            )
            expenditures_qs = expenditures_qs.filter(date_taken__gte=from_dt_aware)

    if to_date_str:
        parsed_to = parse_date(to_date_str)
        if parsed_to:
            to_dt_aware = make_aware(
                dt(parsed_to.year, parsed_to.month, parsed_to.day, 23, 59, 59)
            )
            expenditures_qs = expenditures_qs.filter(date_taken__lte=to_dt_aware)

    total_filtered = (
        expenditures_qs.aggregate(total=Sum("expenditure_amount"))["total"] or 0
    )

    all_years = Year.objects.order_by("year")
    all_months = [m[0] for m in Expenditure.MONTH_CHOICES]

    context = {
        "category": category,
        "expenditures": expenditures_qs.order_by("-date_created"),
        "total": total_filtered,
        "year_filter": year_filter,
        "month_filter": month_filter,
        "purpose_filter": purpose_filter,
        "from_date": from_date_str,
        "to_date": to_date_str,
        "all_years": all_years,
        "all_months": all_months,
    }
    return render(request, "finance/category_expenditure_list.html", context)


@finance_gate
def expenditure_list_all(request):
    year_filter = request.GET.get("year", "")
    month_filter = request.GET.get("month", "")
    category_filter = request.GET.get("category", "")
    purpose_filter = request.GET.get("purpose", "")
    from_date_str = request.GET.get("from_date", "")
    to_date_str = request.GET.get("to_date", "")

    expenditures_qs = Expenditure.objects.all()

    if not year_filter:
        current_year = now().year
        year_filter = str(current_year)

    if year_filter:
        try:
            expenditures_qs = expenditures_qs.filter(year__year=year_filter)
        except Exception:
            pass

    if month_filter:
        expenditures_qs = expenditures_qs.filter(month=month_filter)

    if category_filter:
        expenditures_qs = expenditures_qs.filter(category__pk=category_filter)

    if purpose_filter:
        expenditures_qs = expenditures_qs.filter(
            expenditure_purpose__icontains=purpose_filter
        )

    if from_date_str:
        parsed_from = parse_date(from_date_str)
        if parsed_from:
            from_dt_aware = make_aware(
                dt(parsed_from.year, parsed_from.month, parsed_from.day)
            )
            expenditures_qs = expenditures_qs.filter(date_taken__gte=from_dt_aware)

    if to_date_str:
        parsed_to = parse_date(to_date_str)
        if parsed_to:
            to_dt_aware = make_aware(
                dt(parsed_to.year, parsed_to.month, parsed_to.day, 23, 59, 59)
            )
            expenditures_qs = expenditures_qs.filter(date_taken__lte=to_dt_aware)

    cat_ids = expenditures_qs.values_list("category", flat=True).distinct()
    categories = Category.objects.filter(pk__in=cat_ids).order_by("name")

    overall_sum = (
        expenditures_qs.aggregate(total=Sum("expenditure_amount"))["total"] or 0
    )

    cat_sums = {}
    for c_id in cat_ids:
        cat_sum = (
            expenditures_qs.filter(category_id=c_id)
            .aggregate(cat_total=Sum("expenditure_amount"))["cat_total"]
            or 0
        )
        cat_sums[c_id] = cat_sum

    for c in categories:
        c.cat_sum = cat_sums.get(c.pk, 0)

    context = {
        "categories": categories,
        "overall_sum": overall_sum,
        "year_filter": year_filter,
        "month_filter": month_filter,
        "category_filter": category_filter,
        "purpose_filter": purpose_filter,
        "from_date": from_date_str,
        "to_date": to_date_str,
        "all_years": Year.objects.order_by("year"),
        "all_months": [m[0] for m in Expenditure.MONTH_CHOICES],
        "all_categories": Category.objects.order_by("name"),
    }
    return render(request, "finance/expenditure_list_all.html", context)


@finance_editor_required
def expenditure_delete(request, pk):
    expenditure = get_object_or_404(Expenditure, pk=pk)

    if request.method == "POST":
        expenditure.delete()
        return redirect("expenditure_list_all")

    return render(
        request, "finance/expenditure_confirm_delete.html", {"expenditure": expenditure}
    )


@finance_editor_required
def expenditure_create(request, category_pk):
    category = get_object_or_404(Category, pk=category_pk)

    if request.method == "POST":
        form = ExpenditureForm(request.POST, request.FILES)
        if form.is_valid():
            action = request.POST.get("submit_action") or "save"

            if action == "send_to_chair":
                cd = form.cleaned_data
                ExpenditureRequest.objects.create(
                    purpose=cd.get("expenditure_purpose"),
                    amount=cd.get("expenditure_amount"),
                    description=cd.get("notes") or "",
                    requested_by=request.user,
                )
                messages.success(
                    request,
                    "Request has been sent to the Finance Chair for approval."
                )
                return redirect("treasurer_request_list")

            expenditure = form.save(commit=False)
            expenditure.category = category
            expenditure.save()
            messages.success(request, "Expenditure saved successfully.")
            return redirect("category_list")
    else:
        form = ExpenditureForm()

    return render(
        request,
        "finance/expenditure_form_chair_flow.html",
        {
            "form": form,
            "title": f"Create Expenditure for {category.name}",
            "btn_label": "Save Expenditure",
        },
    )


@finance_editor_required
def expenditure_update(request, pk):
    expenditure = get_object_or_404(Expenditure, pk=pk)

    if request.method == "POST":
        form = ExpenditureForm(request.POST, request.FILES, instance=expenditure)
        if form.is_valid():
            form.save()
            return redirect("category_list")
    else:
        form = ExpenditureForm(instance=expenditure)

    return render(
        request,
        "finance/expenditure_form.html",
        {
            "form": form,
            "title": f"Update Expenditure: {expenditure.category.name}",
            "btn_label": "Save Changes",
        },
    )


@finance_editor_required
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)

    if request.method == "POST":
        category.delete()
        return redirect("category_list")

    return render(
        request, "finance/category_confirm_delete.html", {"category": category}
    )


@finance_gate
def category_list(request):
    cats = Category.objects.all().order_by("name")
    return render(request, "finance/category_list.html", {"categories": cats})


@finance_editor_required
def category_create(request):
    if request.method == "POST":
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("category_list")
    else:
        form = CategoryForm()

    return render(
        request,
        "finance/category_form.html",
        {
            "form": form,
            "title": "Create Category",
            "btn_label": "Create",
        },
    )


@finance_editor_required
def category_update(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            return redirect("category_list")
    else:
        form = CategoryForm(instance=category)

    return render(
        request,
        "finance/category_form.html",
        {
            "form": form,
            "title": "Update Category",
            "btn_label": "Save Changes",
        },
    )


# ============ Offering Category & Offerings by Category ============
@finance_editor_required
def offering_category_create(request):
    if request.method == "POST":
        form = OfferingCategoryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("offering_category_list")
    else:
        form = OfferingCategoryForm()

    context = {
        "form": form,
        "title": "Create Offering Category",
        "btn_label": "Create",
    }
    return render(request, "finance/offering_category_form.html", context)


@finance_editor_required
def offering_category_update(request, pk):
    category = get_object_or_404(OfferingCategory, pk=pk)

    if request.method == "POST":
        form = OfferingCategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            return redirect("offering_category_list")
    else:
        form = OfferingCategoryForm(instance=category)

    context = {
        "form": form,
        "category": category,
        "title": "Update Offering Category",
        "btn_label": "Save Changes",
    }
    return render(request, "finance/offering_category_form.html", context)


@finance_editor_required
def offering_category_delete(request, pk):
    category = get_object_or_404(OfferingCategory, pk=pk)

    if request.method == "POST":
        category.delete()
        return redirect("offering_category_list")

    context = {"category": category}
    return render(request, "finance/offering_category_confirm_delete.html", context)


@finance_gate
def offering_category_list(request):
    categories = OfferingCategory.objects.all().order_by("name")
    return render(
        request,
        "finance/offering_category_list.html",
        {"categories": categories},
    )


offerings_category_list = offering_category_list


@finance_gate
def offerings_by_category_list(request, cat_pk):
    category = get_object_or_404(OfferingCategory, pk=cat_pk)

    try:
        offerings_qs = category.offerings.all()
    except AttributeError:
        offerings_qs = Offerings.objects.filter(offering_category=category)

    offerings_qs = offerings_qs.select_related(
        "offering_category", "year", "collected_by", "recorded_by", "outstation"
    ).order_by("-date_given", "-id")

    year_param = request.GET.get("year")
    collected_by_filter = request.GET.get("collected_by", "").strip()
    recorded_by_filter = request.GET.get("recorded_by", "").strip()
    mass_name_filter = request.GET.get("mass_name", "").strip()
    from_date_str = request.GET.get("from_date", "").strip()
    to_date_str = request.GET.get("to_date", "").strip()

    if year_param is None:
        current_year_obj = Year.objects.filter(is_current=True).first()
        year_filter = str(current_year_obj.year) if current_year_obj else ""
    else:
        year_filter = year_param

    if year_filter:
        offerings_qs = offerings_qs.filter(year__year=year_filter)
    if collected_by_filter:
        offerings_qs = offerings_qs.filter(
            collected_by__full_name__icontains=collected_by_filter
        )
    if recorded_by_filter:
        offerings_qs = offerings_qs.filter(
            recorded_by__full_name__icontains=recorded_by_filter
        )
    if mass_name_filter:
        offerings_qs = offerings_qs.filter(mass_name__icontains=mass_name_filter)

    if from_date_str:
        parsed_from = parse_date(from_date_str)
        if parsed_from:
            offerings_qs = offerings_qs.filter(date_given__gte=parsed_from)

    if to_date_str:
        parsed_to = parse_date(to_date_str)
        if parsed_to:
            offerings_qs = offerings_qs.filter(date_given__lte=parsed_to)

    total_offerings = (
        offerings_qs.aggregate(Sum("amount"))["amount__sum"] or 0
    )

    context = {
        "category": category,
        "offerings": offerings_qs,
        "total_offerings": total_offerings,
        "years": Year.objects.order_by("year"),
        "collected_by_members": ChurchMember.objects.filter(status="Active"),
        "recorded_by_members": ChurchMember.objects.filter(status="Active"),
        "year_filter": year_filter,
        "collected_by_filter": collected_by_filter,
        "recorded_by_filter": recorded_by_filter,
        "mass_name_filter": mass_name_filter,
        "from_date": from_date_str,
        "to_date": to_date_str,
    }
    return render(request, "finance/offerings_by_category_list.html", context)


# ============ General Finance Report ============
@finance_gate
def finance_general_report(request):
    ctx = build_finance_report_context(request)
    ctx["page_title"] = "General Finance Report"
    ctx["page_subtitle"] = (
        "Modern consolidated report for offerings, pledges, contributions, "
        "facility renting, and expenditure."
    )
    return render(request, "finance/finance_general_report.html", ctx)


@finance_gate
def finance_report_printable(request):
    ctx = build_finance_report_context(request)
    ctx["now"] = timezone.now()
    ctx["PRINT_VIEW"] = True
    ctx["page_title"] = "Printable General Finance Report"
    ctx["page_subtitle"] = "Prepared for printing and PDF export."
    return render(request, "finance/print_report_printable.html", ctx)


# ============ Treasurer Flow ============
@parish_treasurer_required
def treasurer_request_create(request):
    if request.method == "POST":
        form = ExpenditureRequestForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.requested_by = request.user
            obj.save()

            FinanceApprovalLog.objects.create(
                request=obj,
                action=FinanceApprovalLog.ACTION_SUBMIT,
                actor=request.user,
                note=obj.description or "",
            )

            notify_roles(
                "Ombi Jipya la Matumizi",
                f"{request.user.get_full_name() or request.user.username} ameomba TZS {obj.amount} kwa kusudi: {obj.purpose}.",
            )
            messages.success(
                request,
                "✅ Ombi limewasilishwa. Linangojea idhini ya Mwenyekiti wa Fedha.",
            )
            return redirect("treasurer_request_list")
        messages.error(request, "⚠️ Hakikisha fomu imejazwa vizuri.")
    else:
        form = ExpenditureRequestForm()

    return render(request, "finance/treasurer_request_form.html", {"form": form})


@parish_treasurer_required
def treasurer_request_list(request):
    qs = ExpenditureRequest.objects.filter(requested_by=request.user).order_by(
        "-created_at"
    )
    ctx = {
        "requests": qs,
        "total_pending": qs.filter(
            status=ExpenditureRequest.STATUS_PENDING
        ).aggregate(Sum("amount"))["amount__sum"]
        or 0,
        "total_approved": qs.filter(
            status=ExpenditureRequest.STATUS_APPROVED
        ).aggregate(Sum("amount"))["amount__sum"]
        or 0,
        "total_released": qs.filter(funds_released=True).aggregate(Sum("amount"))[
            "amount__sum"
        ]
        or 0,
    }
    return render(request, "finance/treasurer_request_list.html", ctx)


@parish_treasurer_required
def treasurer_release_funds(request, pk):
    obj = get_object_or_404(ExpenditureRequest, pk=pk)
    if not obj.can_release:
        messages.error(
            request,
            "🚫 Fedha haziwezi kutolewa mpaka ombi liwe APPROVED na bado halijatolewa.",
        )
        return redirect("treasurer_request_list")

    obj.funds_released = True
    obj.funds_released_at = timezone.now()
    obj.save()

    FinanceApprovalLog.objects.create(
        request=obj,
        action=FinanceApprovalLog.ACTION_RELEASE,
        actor=request.user,
        note="Funds released",
    )

    notify_roles(
        "Fedha Zimetolewa",
        f"Fedha {obj.amount} TZS zimetolewa kwa ombi: {obj.purpose}.",
    )
    messages.success(request, "💸 Fedha zimetolewa.")
    return redirect("treasurer_request_list")


# ============ Finance Chair Flow ============
@finance_chair_required
def finance_chair_dashboard(request):
    base_qs = ExpenditureRequest.objects.select_related(
        "requested_by", "approved_by"
    ).all()

    stats = {
        "pending": base_qs.filter(status=ExpenditureRequest.STATUS_PENDING).count(),
        "approved": base_qs.filter(status=ExpenditureRequest.STATUS_APPROVED).count(),
        "rejected": base_qs.filter(status=ExpenditureRequest.STATUS_REJECTED).count(),
        "sum_pending": base_qs.filter(
            status=ExpenditureRequest.STATUS_PENDING
        ).aggregate(Sum("amount"))["amount__sum"] or 0,
        "sum_approved": base_qs.filter(
            status=ExpenditureRequest.STATUS_APPROVED
        ).aggregate(Sum("amount"))["amount__sum"] or 0,
        "sum_released": base_qs.filter(funds_released=True).aggregate(Sum("amount"))[
            "amount__sum"
        ] or 0,
    }

    range_val = (request.GET.get("range") or "today").strip().lower()
    status_filter = (request.GET.get("status") or "pending").strip().lower()
    q = (request.GET.get("q") or "").strip()

    qs = base_qs.order_by("-created_at")

    now_dt = timezone.now()
    today = timezone.localdate()

    if range_val == "today":
        qs = qs.filter(created_at__date=today)
    elif range_val == "week":
        qs = qs.filter(created_at__gte=now_dt - timedelta(days=7))
    elif range_val == "month":
        qs = qs.filter(created_at__gte=now_dt - timedelta(days=30))
    elif range_val == "all":
        pass
    else:
        range_val = "today"
        qs = qs.filter(created_at__date=today)

    if status_filter == "pending":
        qs = qs.filter(status=ExpenditureRequest.STATUS_PENDING)
    elif status_filter == "approved":
        qs = qs.filter(status=ExpenditureRequest.STATUS_APPROVED)
    elif status_filter == "rejected":
        qs = qs.filter(status=ExpenditureRequest.STATUS_REJECTED)
    elif status_filter == "any":
        pass
    else:
        status_filter = "pending"
        qs = qs.filter(status=ExpenditureRequest.STATUS_PENDING)

    if q:
        qs = qs.filter(
            Q(purpose__icontains=q)
            | Q(description__icontains=q)
            | Q(requested_by__username__icontains=q)
            | Q(requested_by__first_name__icontains=q)
            | Q(requested_by__last_name__icontains=q)
        )

    return render(
        request,
        "finance/finance_chair_dashboard.html",
        {
            "requests": qs,
            "stats": stats,
            "range": range_val,
            "status_filter": status_filter,
            "q": q,
        },
    )


@login_required(login_url=LOGIN_URL)
def finance_chair_details(request):
    if not _is_finance_chair(request.user):
        return redirect("finance_no_access")

    user = request.user

    leader = None
    member = None

    try:
        from leaders.models import Leader
        leader = Leader.objects.filter(user=user).first()
    except Exception:
        leader = None

    try:
        from members.models import ChurchMember as MemberModel
        member = MemberModel.objects.filter(user=user).first()
    except Exception:
        member = None

    account_details = {
        "Username": getattr(user, "username", "—"),
        "Full Name": user.get_full_name() if hasattr(user, "get_full_name") and user.get_full_name() else getattr(user, "username", "—"),
        "Email": getattr(user, "email", "—") or "—",
        "Phone Number": getattr(user, "phone_number", "—") or "—",
        "Role": getattr(user, "user_type", "Finance Chair") or "Finance Chair",
        "Last Login": timezone.localtime(user.last_login).strftime("%d %b %Y %H:%M") if getattr(user, "last_login", None) else "—",
        "Date Joined": timezone.localtime(user.date_joined).strftime("%d %b %Y %H:%M") if getattr(user, "date_joined", None) else "—",
    }

    membership_details = None
    leadership_details = None
    passport_url = None

    if member:
        membership_details = {
            "Full Name": getattr(member, "full_name", "—") or "—",
            "Member ID": getattr(member, "member_id", "—") or "—",
            "Gender": getattr(member, "gender", "—") or "—",
            "Phone Number": getattr(member, "phone_number", "—") or "—",
            "Email": getattr(member, "email", "—") or "—",
            "Address": getattr(member, "address", "—") or "—",
            "Status": getattr(member, "status", "—") or "—",
        }

        try:
            if getattr(member, "passport", None):
                passport_url = member.passport.url
        except Exception:
            passport_url = None

    if leader:
        leadership_details = {
            "Leader Record": str(leader),
            "Occupation": getattr(leader, "occupation", "—") or "—",
            "Start Date": leader.start_date.strftime("%d %b %Y") if getattr(leader, "start_date", None) else "—",
            "Responsibilities": getattr(leader, "responsibilities", "—") or "—",
        }

        try:
            if not passport_url and getattr(leader, "passport", None):
                passport_url = leader.passport.url
        except Exception:
            pass

    context = {
        "user_obj": user,
        "leader": leader,
        "member": member,
        "passport_url": passport_url,
        "account_details": account_details,
        "membership_details": membership_details,
        "leadership_details": leadership_details,
    }
    return render(request, "finance/finance_chair_details.html", context)


@login_required(login_url=LOGIN_URL)
def finance_chair_upload_profile_picture(request):
    if not _is_finance_chair(request.user):
        return redirect("finance_no_access")

    user = request.user

    if not hasattr(user, "profile_picture"):
        messages.error(request, "This account does not support profile picture upload.")
        return redirect("finance_chair_details")

    if request.method == "POST":
        picture = request.FILES.get("profile_picture")

        if not picture:
            messages.error(request, "Please choose an image first.")
            return redirect("finance_chair_upload_profile_picture")

        user.profile_picture = picture
        user.save(update_fields=["profile_picture"])
        messages.success(request, "✅ Profile picture uploaded successfully.")
        return redirect("finance_chair_details")

    return render(
        request,
        "finance/finance_chair_upload_profile_picture.html",
        {
            "user_obj": user,
        },
    )


@finance_chair_required
def finance_chair_request_detail(request, pk):
    obj = get_object_or_404(
        ExpenditureRequest.objects.select_related("requested_by", "approved_by"),
        pk=pk,
    )
    logs = obj.logs.select_related("actor").all()

    if request.method == "POST":
        form = ChairDecisionForm(request.POST, instance=obj)
        if form.is_valid():
            old_status = obj.status

            obj = form.save(commit=False)
            obj.approved_by = request.user

            if (
                obj.status in [
                    ExpenditureRequest.STATUS_APPROVED,
                    ExpenditureRequest.STATUS_REJECTED,
                ]
                and not obj.approved_at
            ):
                obj.approved_at = timezone.now()

            obj.save()

            action = None
            if old_status != obj.status:
                if obj.status == ExpenditureRequest.STATUS_APPROVED:
                    action = FinanceApprovalLog.ACTION_APPROVE
                elif obj.status == ExpenditureRequest.STATUS_REJECTED:
                    action = FinanceApprovalLog.ACTION_REJECT

            if action:
                FinanceApprovalLog.objects.create(
                    request=obj,
                    action=action,
                    actor=request.user,
                    note=obj.chair_note or "",
                )

            created_exp = _create_expenditure_from_request(obj, actor=request.user)

            if created_exp:
                messages.success(
                    request,
                    f"Decision saved and expenditure #{created_exp.pk} created for the accountant.",
                )
            else:
                messages.success(request, "Decision saved successfully.")

            return redirect("finance_chair_request_detail", pk=obj.pk)
        messages.error(request, "Please fix the errors in the form.")
    else:
        form = ChairDecisionForm(instance=obj)

    return render(
        request,
        "finance/finance_chair_request_detail.html",
        {
            "obj": obj,
            "logs": logs,
            "form": form,
        },
    )


@finance_chair_required
@require_POST
def finance_chair_approve(request, pk):
    try:
        with transaction.atomic():
            obj = ExpenditureRequest.objects.select_for_update().get(pk=pk)

            form = ChairDecisionForm(request.POST, instance=obj)
            if not form.is_valid():
                messages.error(request, "⚠️ Please check the form or add a comment.")
                return redirect("finance_chair_request_detail", pk=pk)

            if obj.status != ExpenditureRequest.STATUS_PENDING:
                messages.info(
                    request,
                    "ℹ️ This request has already been approved or rejected.",
                )
                return redirect("finance_chair_request_detail", pk=pk)

            old_status = obj.status

            obj = form.save(commit=False)
            obj.status = ExpenditureRequest.STATUS_APPROVED
            obj.approved_by = request.user
            obj.approved_at = timezone.now()
            obj.save()

            if old_status != obj.status:
                FinanceApprovalLog.objects.create(
                    request=obj,
                    action=FinanceApprovalLog.ACTION_APPROVE,
                    actor=request.user,
                    note=obj.chair_note or "",
                )

            created_exp = _create_expenditure_from_request(obj, actor=request.user)

            amount_txt = f"{obj.amount:,.2f}"
            transaction.on_commit(
                lambda: notify_roles(
                    "Ombi LIMEIDHINISHWA",
                    f"Ombi la {amount_txt} TZS (kusudi: {obj.purpose}) limeidhinishwa na Mwenyekiti wa Fedha.",
                )
            )

        if created_exp:
            messages.success(
                request,
                f"✅ Request approved and expenditure #{created_exp.pk} created.",
            )
        else:
            messages.success(request, "✅ Request approved.")

        return redirect("finance_chair_request_detail", pk=obj.pk)

    except ExpenditureRequest.DoesNotExist:
        messages.error(request, "🚫 Request not found.")
        return redirect("finance_chair_dashboard")


@finance_chair_required
@require_POST
def finance_chair_reject(request, pk):
    try:
        with transaction.atomic():
            obj = ExpenditureRequest.objects.select_for_update().get(pk=pk)

            form = ChairDecisionForm(request.POST, instance=obj)
            if not form.is_valid():
                messages.error(request, "⚠️ Please check the form or add a comment.")
                return redirect("finance_chair_request_detail", pk=pk)

            if obj.status != ExpenditureRequest.STATUS_PENDING:
                messages.info(
                    request,
                    "ℹ️ This request has already been approved or rejected.",
                )
                return redirect("finance_chair_request_detail", pk=pk)

            obj = form.save(commit=False)
            obj.status = ExpenditureRequest.STATUS_REJECTED
            obj.approved_by = request.user
            obj.approved_at = timezone.now()
            obj.save()

            FinanceApprovalLog.objects.create(
                request=obj,
                action=FinanceApprovalLog.ACTION_REJECT,
                actor=request.user,
                note=obj.chair_note or "",
            )

            reason = obj.chair_note or "—"
            amount_txt = f"{obj.amount:,.2f}"
            transaction.on_commit(
                lambda: notify_roles(
                    "Ombi LIMEKATALIWA",
                    f"Ombi la {amount_txt} TZS (kusudi: {obj.purpose}) limekataliwa. Sababu: {reason}",
                )
            )

        messages.info(request, "ℹ️ Request has been rejected.")
        return redirect("finance_chair_request_detail", pk=obj.pk)

    except ExpenditureRequest.DoesNotExist:
        messages.error(request, "🚫 Request not found.")
        return redirect("finance_chair_dashboard")


# ============ Finance Chair Reports (VIEW ONLY) ============
@finance_chair_required
def finance_chair_offerings_report(request):
    offerings_qs = (
        Offerings.objects.select_related(
            "offering_category", "year", "collected_by", "recorded_by", "outstation"
        )
        .all()
        .order_by("-date_given", "-id")
    )

    year_param = (request.GET.get("year") or "").strip()
    category_param = (request.GET.get("category") or "").strip()
    from_date_str = (request.GET.get("from_date") or "").strip()
    to_date_str = (request.GET.get("to_date") or "").strip()

    if year_param:
        try:
            offerings_qs = offerings_qs.filter(year__year=year_param)
        except FieldError:
            pass
    else:
        current_year_obj = Year.objects.filter(is_current=True).first()
        if current_year_obj:
            offerings_qs = offerings_qs.filter(year=current_year_obj)
            year_param = str(current_year_obj.year)

    if category_param:
        try:
            offerings_qs = offerings_qs.filter(offering_category__pk=category_param)
        except FieldError:
            pass

    if from_date_str:
        d_from = parse_date(from_date_str)
        if d_from:
            offerings_qs = offerings_qs.filter(date_given__gte=d_from)

    if to_date_str:
        d_to = parse_date(to_date_str)
        if d_to:
            offerings_qs = offerings_qs.filter(date_given__lte=d_to)

    total_amount = offerings_qs.aggregate(total=Sum("amount"))["total"] or 0

    today = timezone.localdate()
    this_year_total = (
        offerings_qs.filter(date_given__year=today.year)
        .aggregate(total=Sum("amount"))["total"]
        or 0
    )
    this_month_total = (
        offerings_qs.filter(
            date_given__year=today.year, date_given__month=today.month
        ).aggregate(total=Sum("amount"))["total"]
        or 0
    )

    stats = {
        "total_amount": total_amount,
        "this_year": this_year_total,
        "this_month": this_month_total,
        "records_count": offerings_qs.count(),
    }

    context = {
        "offerings": offerings_qs,
        "stats": stats,
        "year_filter": year_param,
        "category_filter": category_param,
        "from_date": from_date_str,
        "to_date": to_date_str,
        "categories": OfferingCategory.objects.all().order_by("name"),
        "years": Year.objects.order_by("year"),
    }
    return render(request, "finance/finance_chair_offerings_report.html", context)


@finance_chair_required
def finance_chair_pledges_report(request):
    qs = Pledge.objects.all().order_by("-date_given")

    q_member = (request.GET.get("member") or "").strip()
    q_env = (request.GET.get("envelope") or "").strip()
    q_year = (request.GET.get("year") or "").strip()
    q_month = (request.GET.get("month") or "").strip()
    q_from = (request.GET.get("from_date") or "").strip()
    q_to = (request.GET.get("to_date") or "").strip()

    if q_env:
        try:
            qs = qs.filter(envelope_number__icontains=q_env)
        except FieldError:
            pass

    if q_year:
        try:
            qs = qs.filter(year=str(q_year))
        except FieldError:
            pass

    if q_month and q_month.lower() not in ("all", "all months"):
        try:
            qs = qs.filter(month__icontains=q_month)
        except FieldError:
            pass

    if q_member:
        try:
            qs = qs.filter(
                Q(member__full_name__icontains=q_member)
                | Q(member__phone_number__icontains=q_member)
                | Q(member__address__icontains=q_member)
            )
        except FieldError:
            try:
                qs = qs.filter(member_display__icontains=q_member)
            except FieldError:
                pass

    def _parse_date_local(s):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return dt.strptime(s, fmt).date()
            except Exception:
                continue
        return None

    d_from = _parse_date_local(q_from) if q_from else None
    d_to = _parse_date_local(q_to) if q_to else None

    if d_from:
        try:
            qs = qs.filter(date_given__gte=d_from)
        except FieldError:
            pass

    if d_to:
        try:
            qs = qs.filter(date_given__lte=d_to)
        except FieldError:
            pass

    totals = qs.aggregate(
        total_pledge=Sum("pledge_amount"),
        total_construction=Sum("pledge_for_construction"),
    )
    total_pledge = totals.get("total_pledge") or Decimal("0")
    total_construction = totals.get("total_construction") or Decimal("0")
    overall_total = total_pledge + total_construction

    stats = {
        "total_pledge": total_pledge,
        "total_construction": total_construction,
        "overall_total": overall_total,
        "records_count": qs.count(),
    }

    for p in qs:
        total = getattr(p, "pledge_amount", None) or Decimal("0")
        red = getattr(p, "reduced_amount", None) or Decimal("0")
        rem_attr = getattr(p, "remaining_amount", None)
        p.remaining_display = (
            rem_attr if rem_attr is not None else max(Decimal("0"), total - red)
        )

    context = {
        "pledges": qs,
        "stats": stats,
        "q_member": q_member,
        "q_env": q_env,
        "selected_year": q_year,
        "selected_month": q_month,
        "from_date": q_from,
        "to_date": q_to,
    }

    return render(request, "finance/pledges_list_chair.html", context)


@finance_chair_required
def finance_chair_special_contributions_report(request):
    selected_type = (request.GET.get("type") or "ALL").upper()
    q_name = (request.GET.get("name") or "").strip()

    qs = SpecialContribution.objects.all().order_by("name")

    if selected_type != "ALL":
        qs = qs.filter(contribution_type=selected_type)

    if q_name:
        qs = qs.filter(
            Q(name__icontains=q_name) |
            Q(description__icontains=q_name)
        )

    qs = qs.annotate(total_amount=Sum("donation_item_funds__amount"))

    diocesan_contribs = qs.filter(contribution_type="DIOCESAN")
    jimbo_contribs = qs.filter(contribution_type="JIMBO")
    fellowship_contribs = qs.filter(contribution_type="FELLOWSHIP")

    total_diocesan = (
        diocesan_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    )
    total_jimbo = (
        jimbo_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    )
    total_fellowship = (
        fellowship_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    )
    total_all = total_diocesan + total_jimbo + total_fellowship

    ctx = {
        "diocesan_contribs": diocesan_contribs,
        "jimbo_contribs": jimbo_contribs,
        "fellowship_contribs": fellowship_contribs,
        "total_diocesan": total_diocesan,
        "total_jimbo": total_jimbo,
        "total_fellowship": total_fellowship,
        "total_all": total_all,
        "selected_type": selected_type,
        "q_name": q_name,
    }
    return render(
        request,
        "finance/finance_chair_special_contributions_report.html",
        ctx,
    )


@finance_chair_required
def finance_chair_facility_renting_report(request):
    rentings = FacilityRenting.objects.all().order_by("-date_rented")

    total_amount = rentings.aggregate(total=Sum("amount"))["total"] or 0

    try:
        active_count = rentings.filter(is_active=True).count()
    except FieldError:
        active_count = 0

    properties = ChurchAsset.objects.filter(
        asset_type__in=["Building", "Electronics", "Equipment", "Vehicle"]
    )

    ctx = {
        "rentings": rentings,
        "total_amount": total_amount,
        "active_count": active_count,
        "properties": properties,
    }
    return render(
        request,
        "finance/finance_chair_facility_renting_report.html",
        ctx,
    )


# ============ All Donation Item Funds ============
@finance_gate
def all_donation_item_funds(request):
    selected_year = request.GET.get("year")

    contributions = SpecialContribution.objects.all().order_by("name")
    years = Year.objects.all().order_by("-year")

    contribution_data = {}
    for contribution in contributions:
        qs = (
            DonationItemFund.objects.filter(contribution_type=contribution)
            .select_related("member", "year", "contribution_type")
            .order_by("-date_given", "-created_at", "-id")
        )
        if selected_year:
            qs = qs.filter(year__year=selected_year)

        contribution_data[contribution] = qs

    context = {
        "contributions": contributions,
        "contribution_data": contribution_data,
        "years": years,
        "selected_year": selected_year,
        "title": "All Donation Item Funds",
    }
    return render(request, "finance/all_donation_item_funds.html", context)


# ==============================
# Finance-side Evangelist Records
# ==============================
@finance_gate
def finance_evangelist_records(request):
    from evangelist.finance_views import (
        _get_finance_base_querysets,
        _apply_scope_to_finance_querysets,
        _combine_finance_rows,
        _sum_amount,
    )

    pledges, offerings, specials = _get_finance_base_querysets()
    pledges, offerings, specials, show_all = _apply_scope_to_finance_querysets(
        pledges,
        offerings,
        specials,
        request.user,
    )

    rows = _combine_finance_rows(pledges, offerings, specials)

    pledge_total = _sum_amount(pledges, "pledge_amount")
    pledge_construction_total = _sum_amount(pledges, "pledge_for_construction")
    offering_total = _sum_amount(offerings, "amount")
    special_total = _sum_amount(specials, "amount")
    grand_total = pledge_total + pledge_construction_total + offering_total + special_total

    context = {
        "rows": rows,
        "records_count": len(rows),
        "pledge_total": pledge_total,
        "pledge_construction_total": pledge_construction_total,
        "offering_total": offering_total,
        "special_total": special_total,
        "grand_total": grand_total,
        "scope_mode": "all" if show_all else "mine",
        "scope_title": "All Finance Records" if show_all else "My Finance Records",
    }
    return render(request, "finance/evangelist/finance_list.html", context)


@finance_gate
def finance_evangelist_record_detail(request):
    from evangelist.finance_views import (
        _get_finance_base_querysets,
        _apply_scope_to_single_queryset,
        _safe_record_id,
        _latest_or_none,
    )

    record_type = request.GET.get("type")
    record_id = _safe_record_id(request)

    pledges, offerings, specials = _get_finance_base_querysets()
    pledges = _apply_scope_to_single_queryset(pledges, request.user)
    offerings = _apply_scope_to_single_queryset(offerings, request.user)
    specials = _apply_scope_to_single_queryset(specials, request.user)

    record = None
    label = "Finance Detail"

    if record_type == "pledge":
        if record_id:
            record = get_object_or_404(pledges, pk=record_id)
        else:
            record = _latest_or_none(pledges)
        label = "Pledge"

    elif record_type == "offering":
        if record_id:
            record = get_object_or_404(offerings, pk=record_id)
        else:
            record = _latest_or_none(offerings)
        label = "Offering"

    elif record_type == "special_contribution":
        if record_id:
            record = get_object_or_404(specials, pk=record_id)
        else:
            record = _latest_or_none(specials)
        label = "Special Contribution"

    else:
        latest_candidates = []

        pledge = _latest_or_none(pledges)
        offering = _latest_or_none(offerings)
        special = _latest_or_none(specials)

        if pledge:
            latest_candidates.append(("Pledge", pledge, pledge.date_given))
        if offering:
            latest_candidates.append(("Offering", offering, offering.date_given))
        if special:
            latest_candidates.append(("Special Contribution", special, special.date_given))

        if latest_candidates:
            latest_candidates.sort(key=lambda x: x[2], reverse=True)
            label, record, _ = latest_candidates[0]

    context = {
        "record": record,
        "record_type_label": label,
    }
    return render(request, "finance/evangelist/finance_detail.html", context)


@finance_gate
def finance_evangelist_street_summary(request):
    from evangelist.finance_views import (
        _can_view_all_finance,
        _get_finance_base_querysets,
        _build_finance_summary_rows,
    )

    if not _can_view_all_finance(request.user):
        messages.error(request, "You do not have permission to view this summary.")
        return redirect("finance_home")

    pledges, offerings, specials = _get_finance_base_querysets()
    rows = _build_finance_summary_rows(pledges, offerings, specials)

    overall = {
        "pledge_total": sum((row["pledge_total"] for row in rows), Decimal("0.00")),
        "construction_total": sum((row["construction_total"] for row in rows), Decimal("0.00")),
        "offering_total": sum((row["offering_total"] for row in rows), Decimal("0.00")),
        "special_total": sum((row["special_total"] for row in rows), Decimal("0.00")),
        "grand_total": sum((row["grand_total"] for row in rows), Decimal("0.00")),
        "records_count": sum((row["records_count"] for row in rows), 0),
        "evangelist_count": len(rows),
    }

    context = {
        "rows": rows,
        "overall": overall,
    }
    return render(request, "finance/evangelist/street_summary.html", context)


@finance_gate
def finance_evangelist_street_detail(request):
    from evangelist.finance_views import (
        _can_view_all_finance,
        _string_value,
        _get_finance_base_querysets,
        _filter_summary_target_records,
        _combine_finance_rows,
        _sum_amount,
    )

    if not _can_view_all_finance(request.user):
        messages.error(request, "You do not have permission to view this breakdown.")
        return redirect("finance_home")

    raw_user_id = request.GET.get("user_id")
    evangelist_name = _string_value(request.GET.get("name"))
    street_name = _string_value(request.GET.get("street"))

    try:
        user_id = int(raw_user_id) if raw_user_id else None
    except (TypeError, ValueError):
        user_id = None

    if not user_id and not evangelist_name and not street_name:
        messages.error(request, "No evangelist or street was selected.")
        return redirect("finance_evangelist_street_summary")

    pledges, offerings, specials = _get_finance_base_querysets()

    pledges = _filter_summary_target_records(
        pledges,
        user_id=user_id,
        evangelist_name=evangelist_name,
        street_name=street_name,
    )
    offerings = _filter_summary_target_records(
        offerings,
        user_id=user_id,
        evangelist_name=evangelist_name,
        street_name=street_name,
    )
    specials = _filter_summary_target_records(
        specials,
        user_id=user_id,
        evangelist_name=evangelist_name,
        street_name=street_name,
    )

    rows = _combine_finance_rows(pledges, offerings, specials)

    pledge_total = _sum_amount(pledges, "pledge_amount")
    pledge_construction_total = _sum_amount(pledges, "pledge_for_construction")
    offering_total = _sum_amount(offerings, "amount")
    special_total = _sum_amount(specials, "amount")
    grand_total = pledge_total + pledge_construction_total + offering_total + special_total

    scope_bits = []
    if evangelist_name:
        scope_bits.append(evangelist_name)
    if street_name:
        scope_bits.append(street_name)

    scope_title = " / ".join(scope_bits) if scope_bits else "Evangelist Breakdown"

    context = {
        "scope_title": scope_title,
        "evangelist_name": evangelist_name,
        "street_name": street_name,
        "rows": rows,
        "pledge_total": pledge_total,
        "pledge_construction_total": pledge_construction_total,
        "offering_total": offering_total,
        "special_total": special_total,
        "grand_total": grand_total,
        "pledge_count": pledges.count(),
        "offering_count": offerings.count(),
        "special_count": specials.count(),
        "records_count": len(rows),
    }
    return render(request, "finance/evangelist/street_detail.html", context)
