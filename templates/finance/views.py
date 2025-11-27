# finance/views.py
from __future__ import annotations

# ============ Imports ============
import calendar
from decimal import Decimal
from datetime import datetime as dt, date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import Sum, Q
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
    ExpenditureRequestForm, ChairDecisionForm,
    OfferingsForm, FacilityRentingForm, SpecialContributionForm,
    DonationItemFundForm, PledgeForm, ExpenditureForm, CategoryForm,
    OfferingCategoryForm,
)

# Models
from .models import (
    ExpenditureRequest, FinanceApprovalLog,
    Offerings, OfferingCategory, FacilityRenting,
    SpecialContribution, DonationItemFund, Pledge,
    Expenditure, Category,
)

from settings.models import Year
from members.models import ChurchMember
from properties.models import ChurchAsset


# ============ Common helpers / decorators ============
def is_admin_or_superuser(user):
    return user.is_authenticated and (user.is_superuser or getattr(user, "user_type", "") == "ADMIN")


try:
    from .decorators import finance_chair_required, parish_treasurer_required
except Exception:
    def finance_chair_required(view_func):
        @login_required(login_url="login")
        def _wrapped(request, *args, **kwargs):
            ok = request.user.is_authenticated and request.user.groups.filter(name="Finance Chair").exists()
            return view_func(request, *args, **kwargs) if ok else redirect("login")
        return _wrapped

    def parish_treasurer_required(view_func):
        @login_required(login_url="login")
        def _wrapped(request, *args, **kwargs):
            allowed = ["Parish Treasurer", "Treasurer", "Accountant"]
            ok = request.user.is_authenticated and request.user.groups.filter(name__in=allowed).exists()
            return view_func(request, *args, **kwargs) if ok else redirect("login")
        return _wrapped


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
        end_dt   = at_end(pivot)
        title = f"Siku — {pivot.strftime('%d %b %Y')}"

    elif scope == "week":
        start_date = pivot - timedelta(days=pivot.weekday())
        end_date   = start_date + timedelta(days=6)
        start_dt = at_start(start_date)
        end_dt   = at_end(end_date)
        title = f"Wiki — {start_date.strftime('%d %b %Y')} hadi {end_date.strftime('%d %b %Y')}"

    elif scope == "month":
        year = int(request.GET.get("year") or pivot.year)
        month = int(request.GET.get("month") or pivot.month)
        last_day = calendar.monthrange(year, month)[1]
        start_dt = at_start(dt(year, month, 1).date())
        end_dt   = at_end(dt(year, month, last_day).date())
        title = f"Mwezi — {dt(year, month, 1).strftime('%B %Y')}"

    elif scope == "year":
        year = int(request.GET.get("year") or pivot.year)
        start_dt = at_start(dt(year, 1, 1).date())
        end_dt   = at_end(dt(year, 12, 31).date())
        title = f"Mwaka — {year}"

    else:
        start_dt = at_start(pivot)
        end_dt   = at_end(pivot)
        title = f"Siku — {pivot.strftime('%d %b %Y')}"

    return scope, start_dt, end_dt, title


# ============ Small safe aggregators ============
def _field_exists(model, name: str) -> bool:
    try:
        model._meta.get_field(name)
        return True
    except Exception:
        return False


def _sum_between(model, amount_field: str, start, end, date_field: str):
    """
    Safely sum model.amount_field between start..end inclusive on date_field.
    Returns number (0 if field/model mismatch).
    """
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


# ============ Report Context Builder (A–E, H, I) ============
def build_finance_report_context(request):
    """
    Jenga context KAMILI ya General Finance Report (A–E, H, I) kwa range uliyochagua.
    Hii ndiyo itatumika na view ya screen na ya print — ili namba zifanane 100%.
    """
    Z = Decimal("0")
    scope, start_dt, end_dt, report_title = _resolve_scope_and_range(request)

    # -------- Table A: Offerings by OfferingCategory --------
    categories_data = []
    offering_categories = OfferingCategory.objects.all()
    for cat in offering_categories:
        total_amount = (
            cat.offerings.filter(
                date_given__gte=start_dt.date(),
                date_given__lte=end_dt.date()
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        categories_data.append({"category": cat, "total_amount": total_amount})
    table_a_total = sum(item["total_amount"] for item in categories_data)

    # -------- Table B: Special Diocesan --------
    diocesan_data = []
    diocesan_contributions = SpecialContribution.objects.filter(contribution_type="DIOCESAN")
    for sc in diocesan_contributions:
        total_funds = (
            sc.donation_item_funds.filter(
                date_given__gte=start_dt.date(),
                date_given__lte=end_dt.date()
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        diocesan_data.append({"special_contribution": sc, "total_amount": total_funds})
    diocesan_total = sum(item["total_amount"] for item in diocesan_data)
    sum_table_a_b = table_a_total + diocesan_total

    # -------- Table C: Jimbo --------
    jimbo_data = []
    jimbo_contributions = SpecialContribution.objects.filter(contribution_type="JIMBO")
    for sc in jimbo_contributions:
        total_funds = (
            sc.donation_item_funds.filter(
                date_given__gte=start_dt.date(),
                date_given__lte=end_dt.date()
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        jimbo_data.append({"special_contribution": sc, "total_amount": total_funds})
    jimbo_total = sum(item["total_amount"] for item in jimbo_data)
    sum_table_a_b_c = table_a_total + diocesan_total + jimbo_total

    # -------- Table D: Fellowship --------
    fellowship_data = []
    fellowship_contributions = SpecialContribution.objects.filter(contribution_type="FELLOWSHIP")
    for sc in fellowship_contributions:
        total_funds = (
            sc.donation_item_funds.filter(
                date_given__gte=start_dt.date(),
                date_given__lte=end_dt.date()
            ).aggregate(Sum("amount"))["amount__sum"]
            or 0
        )
        fellowship_data.append({"special_contribution": sc, "total_amount": total_funds})
    fellowship_total = sum(item["total_amount"] for item in fellowship_data)
    sum_table_a_b_c_d = table_a_total + diocesan_total + jimbo_total + fellowship_total

    # -------- Table E: Extra stats --------
    total_church_members = ChurchMember.objects.filter(status="Active").count()
    average_offering_per_member = (sum_table_a_b_c_d / total_church_members) if total_church_members > 0 else 0

    # -------- Table H: Expenditures by Category --------
    category_expenditures_data = []
    all_expenditure_categories = Category.objects.all()
    for cat in all_expenditure_categories:
        total_spent = (
            cat.expenditures.filter(
                date_taken__gte=start_dt,
                date_taken__lte=end_dt
            ).aggregate(Sum("expenditure_amount"))["expenditure_amount__sum"]
            or 0
        )
        category_expenditures_data.append({"category": cat, "total_spent": total_spent})
    table_h_total = sum(item["total_spent"] for item in category_expenditures_data)

    # -------- Table I: Summary Income/Expense --------
    income_offerings = _sum_between(Offerings, "amount", start_dt.date(), end_dt.date(), "date_given")
    income_donations = _sum_between(DonationItemFund, "amount", start_dt.date(), end_dt.date(), "date_given")

    # FacilityRenting (ikiwa model ina fields hizi)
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

    prev_income_off  = _sum_lt(Offerings, "amount", start_dt.date(), "date_given")
    prev_income_don  = _sum_lt(DonationItemFund, "amount", start_dt.date(), "date_given")
    prev_income_rent = 0
    if _field_exists(FacilityRenting, "amount") and _field_exists(FacilityRenting, "date_rented"):
        prev_income_rent = _sum_lt(FacilityRenting, "amount", start_dt.date(), "date_rented")
    prev_expenses    = _sum_lt(Expenditure, "expenditure_amount", start_dt, "date_taken")

    previous_balance = (prev_income_off + prev_income_don + prev_income_rent) - prev_expenses

    total_of_prev_plus_income = previous_balance + overall_monthly_income
    net_this_period = overall_monthly_income - total_monthly_expenses
    overall_remaining = previous_balance + net_this_period

    # Labels za partials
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

    # Month choices (kuondoa .split() error kwenye template)
    months_choices = [(i, calendar.month_name[i]) for i in range(1, 13)]
    selected_month = start_dt.month
    selected_year  = start_dt.year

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

        # Table I
        "report_title": f"Table I — Muhtasari wa Mapato & Matumizi: {report_title}",
        "previous_balance": previous_balance,
        "overall_monthly_income": overall_monthly_income,
        "total_of_prev_balance_and_monthly_income": total_of_prev_plus_income,
        "total_monthly_expenses": total_monthly_expenses,
        "total_remained_this_month": net_this_period,
        "overall_total_remained": overall_remaining,

        # Extras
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

        # Month picker helpers for templates
        "months_choices": months_choices,
        "selected_month": selected_month,
        "selected_year": selected_year,

        # Table J / misc
        "current_datetime": current_datetime,
        "current_year": current_year,
        "current_month": current_month,
    }
    return ctx


# ============ Dashboard / Home ============
@login_required(login_url='login')
@user_passes_test(is_admin_or_superuser, login_url='login')
def finance_home(request):
    offerings_data = get_offerings_data()
    special_contributions_data = get_special_contributions_data()
    asset_finance_data = get_asset_finance_data()
    context = {
        'offerings_data': offerings_data,
        'special_contributions_data': special_contributions_data,
        'asset_finance_data': asset_finance_data,
    }
    return render(request, 'finance/finance_home.html', context)


# ============ Offerings CRUD ============
class AdminOrSuperuserRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return is_admin_or_superuser(self.request.user)

    def handle_no_permission(self):
        return redirect('login')


class OfferingsCreateByCategoryView(LoginRequiredMixin, AdminOrSuperuserRequiredMixin, CreateView):
    model = Offerings
    form_class = OfferingsForm
    template_name = 'finance/offering_form.html'
    success_url = reverse_lazy('offering_category_list')

    def dispatch(self, request, *args, **kwargs):
        self.cat_pk = kwargs.get('cat_pk')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        category = get_object_or_404(OfferingCategory, pk=self.cat_pk)
        form.instance.offering_category = category
        response = super().form_valid(form)
        messages.success(self.request, f"✅ Offering created in category: {category.name}")
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['chosen_category'] = get_object_or_404(OfferingCategory, pk=self.cat_pk)
        return context


class OfferingsUpdateByCategoryView(LoginRequiredMixin, AdminOrSuperuserRequiredMixin, UpdateView):
    model = Offerings
    form_class = OfferingsForm
    template_name = "finance/offering_form.html"
    success_url = reverse_lazy('offering_category_list')

    def dispatch(self, request, *args, **kwargs):
        self.cat_pk = kwargs.get('cat_pk')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        chosen_category = get_object_or_404(OfferingCategory, pk=self.cat_pk)
        offering = form.save(commit=False)
        offering.offering_category = chosen_category
        offering.date_updated = now()
        offering.save()
        messages.success(self.request, f"✅ Offering record updated in category {chosen_category.name}!")
        return super().form_valid(form)


class OfferingsDeleteView(LoginRequiredMixin, AdminOrSuperuserRequiredMixin, DeleteView):
    model = Offerings
    template_name = "finance/offerings_confirm_delete.html"
    success_url = reverse_lazy('offerings_list')

    def delete(self, request, *args, **kwargs):
        messages.success(request, "✅ Offering record deleted successfully.")
        return super().delete(request, *args, **kwargs)


class OfferingsListView(LoginRequiredMixin, AdminOrSuperuserRequiredMixin, ListView):
    model = Offerings
    template_name = "finance/offerings_list.html"
    context_object_name = "offerings"
    ordering = ['-date_given']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        offerings_qs = Offerings.objects.all().order_by('-date_given')
        context["offerings"] = offerings_qs
        context["years"] = Year.objects.all()
        context["collected_by_members"] = ChurchMember.objects.filter(status="Active")
        context["recorded_by_leaders"] = ChurchMember.objects.filter(leader__isnull=False, status="Active")
        context["all_offering_categories"] = OfferingCategory.objects.all()
        context["total_offerings"] = offerings_qs.aggregate(Sum('amount'))['amount__sum'] or 0

        for offering in context["offerings"]:
            offering.time_since_created = timesince(offering.date_created, now())
            offering.time_since_updated = timesince(offering.date_updated, now())

        return context


# ============ Facility Renting CRUD ============
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def facility_renting_create(request):
    if request.method == 'POST':
        form = FacilityRentingForm(request.POST)
        if form.is_valid():
            renting = form.save(commit=False)
            renting.save()
            messages.success(request, '✅ Facility renting record created successfully.')
            return redirect('facility_renting_list')
        else:
            messages.error(request, '❌ Failed to create record. Please check the form fields.')
    else:
        form = FacilityRentingForm()

    context = {
        'form': form,
        'title': 'Create Facility Renting',
        'submit_text': 'Create Record'
    }
    return render(request, 'finance/facility_renting_form.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def facility_renting_update(request, pk):
    renting = get_object_or_404(FacilityRenting, pk=pk)

    if request.method == 'POST':
        form = FacilityRentingForm(request.POST, instance=renting)
        if form.is_valid():
            form.save()
            messages.success(request, '✅ Facility renting record updated successfully.')
            return redirect('facility_renting_list')
        else:
            messages.error(request, '❌ Failed to update record. Please check the form fields.')
    else:
        form = FacilityRentingForm(instance=renting)

    context = {
        'form': form,
        'title': 'Update Facility Renting',
        'submit_text': 'Update Record',
        'renting': renting
    }
    return render(request, 'finance/facility_renting_form.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def facility_renting_list(request):
    rentings = FacilityRenting.objects.all().order_by('-date_rented')
    years = Year.objects.all().order_by('-year')
    properties = ChurchAsset.objects.filter(asset_type__in=['Building', 'Electronics', 'Equipment', 'Vehicle'])

    context = {
        'rentings': rentings,
        'years': years,
        'properties': properties,
        'title': 'Facility Rentings'
    }
    return render(request, 'finance/facility_renting_list.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def facility_renting_delete(request, pk):
    renting = get_object_or_404(FacilityRenting, pk=pk)

    if request.method == "POST":
        renting.delete()
        messages.success(request, "✅ Facility renting deleted successfully!")
        return redirect('facility_renting_list')

    return render(request, 'finance/facility_renting_delete.html', {'renting': renting})


# ============ Special Contribution CRUD ============
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def special_contribution_form(request, pk=None):
    contribution = get_object_or_404(SpecialContribution, pk=pk) if pk else None
    form = SpecialContributionForm(request.POST or None, instance=contribution)

    is_update = pk is not None
    title = "✏️ Update Special Contribution" if is_update else "➕ Add Special Contribution"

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
        {"form": form, "title": title, "is_update": is_update, "contribution": contribution},
    )


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def special_contribution_delete(request, pk):
    contribution = get_object_or_404(SpecialContribution, pk=pk)

    if request.method == 'POST':
        contribution.delete()
        messages.success(request, '🗑️ Special contribution deleted successfully!')
        return redirect('special_contribution_list')

    return render(request, 'finance/special_contribution_delete.html', {'contribution': contribution})


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def special_contribution_list(request):
    selected_type = request.GET.get("type", "ALL").upper()
    q_name = (request.GET.get("name") or "").strip()

    qs = SpecialContribution.objects.all().order_by("name")

    if selected_type != "ALL":
        qs = qs.filter(contribution_type=selected_type)

    if q_name:
        qs = qs.filter(Q(name__icontains=q_name) | Q(description__icontains=q_name))

    qs = qs.annotate(total_amount=Sum("donation_item_funds__amount"))

    diocesan_contribs   = qs.filter(contribution_type="DIOCESAN")
    jimbo_contribs      = qs.filter(contribution_type="JIMBO")
    fellowship_contribs = qs.filter(contribution_type="FELLOWSHIP")

    total_diocesan   = diocesan_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    total_jimbo      = jimbo_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    total_fellowship = fellowship_contribs.aggregate(s=Sum("donation_item_funds__amount"))["s"] or 0
    total_all        = total_diocesan + total_jimbo + total_fellowship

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
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
@transaction.atomic
def donation_item_fund_form(request, contribution_id, pk=None):
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)

    instance = None
    if pk is not None:
        instance = get_object_or_404(
            DonationItemFund,
            pk=pk,
            contribution_type=contribution
        )

    next_url = request.GET.get('next') or request.POST.get('next')

    if request.method == 'POST':
        form = DonationItemFundForm(request.POST, instance=instance)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.contribution_type = contribution
            obj.save()

            action = "updated" if instance else "created"
            messages.success(request, f"✅ Donor {action} successfully.")

            if next_url:
                return redirect(next_url)

            if 'save_add_another' in request.POST:
                return redirect('donation_item_fund_create', contribution_id=contribution.pk)

            return redirect('donation_item_fund_list', contribution_id=contribution.pk)
        else:
            messages.error(request, "⚠️ Please correct the highlighted errors.")
    else:
        initial = {}
        if instance is None:
            initial.setdefault('date_given', timezone.now().date())
            initial.setdefault('period', timezone.now().strftime('%B %Y'))
        form = DonationItemFundForm(instance=instance, initial=initial)

    return render(request, 'finance/donation_item_fund_form.html', {
        'form': form,
        'contribution': contribution,
        'is_update': pk is not None,
        'title': ('Edit Donor' if pk else 'Add Donor'),
        'next': next_url,
    })


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def donation_item_fund_list(request, contribution_id):
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)

    donation_items = (
        DonationItemFund.objects
        .filter(contribution_type=contribution)
        .select_related('member', 'year', 'contribution_type')
    )

    selected_year = request.GET.get('year')
    if selected_year:
        donation_items = donation_items.filter(year__year=selected_year)

    donation_items = donation_items.order_by('-date_given', '-created_at', '-id')

    total_amount = donation_items.aggregate(total=Sum('amount'))['total'] or 0

    years = Year.objects.all().order_by('-year')
    current_year = Year.objects.filter(is_current=True).first()

    context = {
        'contribution': contribution,
        'donation_items': donation_items,
        'donors': donation_items,  # alias
        'total_amount': total_amount,
        'years': years,
        'current_year': current_year.year if current_year else None,
        'selected_year': selected_year,
        'title': f"Manage Donors — {contribution.name}",
    }
    return render(request, 'finance/donation_item_fund_list.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def donation_item_fund_delete(request, contribution_id, pk):
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)
    donation_item_fund = get_object_or_404(DonationItemFund, pk=pk, contribution_type=contribution)

    if request.method == 'POST':
        donation_item_fund.delete()
        messages.success(request, "🗑️ Donation Item Fund deleted successfully!")
        return redirect('donation_item_fund_list', contribution_id=contribution.id)

    return render(request, 'finance/donation_item_fund_delete.html', {
        'donation_item_fund': donation_item_fund,
        'contribution': contribution
    })


# ============ Pledges ============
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
            else:
                return redirect("pledge_create")
        else:
            messages.error(request, "⚠️ Please correct the errors below.")
    else:
        form = PledgeForm(instance=pledge_instance)

    return render(request, "finance/pledge_form.html", {"form": form})


def pledge_list_view(request):
    pledges = Pledge.objects.all().order_by('-date_created')
    all_years = Year.objects.all().order_by('year')
    months_list = [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"
    ]
    current_year_obj = Year.objects.filter(is_current=True).first()
    current_year_val = str(current_year_obj.year) if current_year_obj else ""
    context = {
        'pledges': pledges,
        'all_years': all_years,
        'months_list': months_list,
        'current_year_val': current_year_val,
    }
    return render(request, 'finance/pledge_list.html', context)


def pledge_delete_view(request, pk):
    pledge_obj = get_object_or_404(Pledge, pk=pk)

    if request.method == "POST":
        pledge_obj.delete()
        messages.success(request, "✅ Pledge successfully deleted!")
        return redirect("pledge_list")

    return render(request, "finance/pledge_confirm_delete.html", {"pledge": pledge_obj})


# ============ Expenditures + Categories ============
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def category_expenditure_list(request, category_pk):
    category = get_object_or_404(Category, pk=category_pk)

    year_filter   = request.GET.get('year', '')
    month_filter  = request.GET.get('month', '')
    purpose_filter = request.GET.get('purpose', '')
    from_date_str = request.GET.get('from_date', '')
    to_date_str   = request.GET.get('to_date', '')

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
        expenditures_qs = expenditures_qs.filter(expenditure_purpose__icontains=purpose_filter)

    if from_date_str:
        parsed_from = parse_date(from_date_str)
        if parsed_from:
            from_dt = dt(parsed_from.year, parsed_from.month, parsed_from.day)
            from_dt_aware = make_aware(from_dt)
            expenditures_qs = expenditures_qs.filter(date_taken__gte=from_dt_aware)

    if to_date_str:
        parsed_to = parse_date(to_date_str)
        if parsed_to:
            to_dt = dt(parsed_to.year, parsed_to.month, parsed_to.day, 23, 59, 59)
            to_dt_aware = make_aware(to_dt)
            expenditures_qs = expenditures_qs.filter(date_taken__lte=to_dt_aware)

    total_filtered = expenditures_qs.aggregate(total=Sum('expenditure_amount'))['total'] or 0

    all_years = Year.objects.order_by('year')
    all_months = [m[0] for m in Expenditure.MONTH_CHOICES]

    context = {
        'category': category,
        'expenditures': expenditures_qs.order_by('-date_created'),
        'total': total_filtered,
        'year_filter': year_filter,
        'month_filter': month_filter,
        'purpose_filter': purpose_filter,
        'from_date': from_date_str,
        'to_date': to_date_str,
        'all_years': all_years,
        'all_months': all_months,
    }
    return render(request, 'finance/category_expenditure_list.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def expenditure_list_all(request):
    year_filter    = request.GET.get('year', '')
    month_filter   = request.GET.get('month', '')
    category_filter = request.GET.get('category', '')
    purpose_filter = request.GET.get('purpose', '')
    from_date_str  = request.GET.get('from_date', '')
    to_date_str    = request.GET.get('to_date', '')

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
        expenditures_qs = expenditures_qs.filter(expenditure_purpose__icontains=purpose_filter)

    if from_date_str:
        parsed_from = parse_date(from_date_str)
        if parsed_from:
            from_dt = dt(parsed_from.year, parsed_from.month, parsed_from.day)
            from_dt_aware = make_aware(from_dt)
            expenditures_qs = expenditures_qs.filter(date_taken__gte=from_dt_aware)

    if to_date_str:
        parsed_to = parse_date(to_date_str)
        if parsed_to:
            to_dt = dt(parsed_to.year, parsed_to.month, parsed_to.day, 23, 59, 59)
            to_dt_aware = make_aware(to_dt)
            expenditures_qs = expenditures_qs.filter(date_taken__lte=to_dt_aware)

    cat_ids = expenditures_qs.values_list('category', flat=True).distinct()
    categories = Category.objects.filter(pk__in=cat_ids).order_by('name')

    overall_sum = expenditures_qs.aggregate(total=Sum('expenditure_amount'))['total'] or 0

    cat_sums = {}
    for c_id in cat_ids:
        cat_sum = expenditures_qs.filter(category_id=c_id).aggregate(cat_total=Sum('expenditure_amount'))['cat_total'] or 0
        cat_sums[c_id] = cat_sum

    for c in categories:
        c.cat_sum = cat_sums.get(c.pk, 0)

    context = {
        'categories': categories,
        'overall_sum': overall_sum,
        'year_filter': year_filter,
        'month_filter': month_filter,
        'category_filter': category_filter,
        'purpose_filter': purpose_filter,
        'from_date': from_date_str,
        'to_date': to_date_str,
        'all_years': Year.objects.order_by('year'),
        'all_months': [m[0] for m in Expenditure.MONTH_CHOICES],
        'all_categories': Category.objects.order_by('name'),
    }
    return render(request, 'finance/expenditure_list_all.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def expenditure_delete(request, pk):
    expenditure = get_object_or_404(Expenditure, pk=pk)

    if request.method == 'POST':
        expenditure.delete()
        return redirect('expenditure_list_all')

    return render(request, 'finance/expenditure_confirm_delete.html', {'expenditure': expenditure})


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def expenditure_create(request, category_pk):
    category = get_object_or_404(Category, pk=category_pk)

    if request.method == 'POST':
        form = ExpenditureForm(request.POST, request.FILES)
        if form.is_valid():
            expenditure = form.save(commit=False)
            expenditure.category = category
            expenditure.save()
            return redirect('category_list')
    else:
        form = ExpenditureForm()

    return render(request, 'finance/expenditure_form.html', {
        'form': form,
        'title': f"Create Expenditure for {category.name}",
        'btn_label': 'Create',
    })


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def expenditure_update(request, pk):
    expenditure = get_object_or_404(Expenditure, pk=pk)

    if request.method == 'POST':
        form = ExpenditureForm(request.POST, request.FILES, instance=expenditure)
        if form.is_valid():
            form.save()
            return redirect('category_list')
    else:
        form = ExpenditureForm(instance=expenditure)

    return render(request, 'finance/expenditure_form.html', {
        'form': form,
        'title': f"Update Expenditure: {expenditure.category.name}",
        'btn_label': 'Save Changes',
    })


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)

    if request.method == 'POST':
        category.delete()
        return redirect('category_list')

    return render(request, 'finance/category_confirm_delete.html', {'category': category})


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def category_list(request):
    cats = Category.objects.all().order_by('name')
    return render(request, 'finance/category_list.html', {'categories': cats})


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def category_create(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('category_list')
    else:
        form = CategoryForm()

    return render(request, 'finance/category_form.html', {
        'form': form,
        'title': 'Create Category',
        'btn_label': 'Create',
    })


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def category_update(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        form = CategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            return redirect('category_list')
    else:
        form = CategoryForm(instance=category)

    return render(request, 'finance/category_form.html', {
        'form': form,
        'title': 'Update Category',
        'btn_label': 'Save Changes',
    })


# ============ Offering Category CRUD ============
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def offering_category_create(request):
    if request.method == 'POST':
        form = OfferingCategoryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('offering_category_list')
    else:
        form = OfferingCategoryForm()

    context = {
        'form': form,
        'title': 'Create Offering Category',
        'btn_label': 'Create'
    }
    return render(request, 'finance/offering_category_form.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def offering_category_update(request, pk):
    category = get_object_or_404(OfferingCategory, pk=pk)

    if request.method == 'POST':
        form = OfferingCategoryForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            return redirect('offering_category_list')
    else:
        form = OfferingCategoryForm(instance=category)

    context = {
        'form': form,
        'category': category,                 # hiari, kama template itahitaji
        'title': 'Update Offering Category',
        'btn_label': 'Save Changes',
    }
    return render(request, 'finance/offering_category_form.html', context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def offering_category_delete(request, pk):
    category = get_object_or_404(OfferingCategory, pk=pk)

    if request.method == 'POST':
        category.delete()
        return redirect('offering_category_list')

    context = {'category': category}
    return render(request, 'finance/offering_category_confirm_delete.html', context)


# --- imports (weka juu ya file la views.py) ---
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.db.models import Sum, Q
from django.shortcuts import render, get_object_or_404
from django.utils.dateparse import parse_date

from .models import OfferingCategory, Offerings, Year, ChurchMember


# Helper: ruhusu admin/superuser
def is_admin_or_superuser(user):
    return user.is_superuser or (hasattr(user, "is_admin") and user.is_admin)


# View inayolingana na urls.py -> name="offering_category_list"
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def offering_category_list(request):
    categories = OfferingCategory.objects.all().order_by('name')
    return render(
        request,
        'finance/offering_category_list.html',
        {'categories': categories}
    )


# Backwards compatibility: kama sehemu nyingine ilitumia jina la zamani
offerings_category_list = offering_category_list


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def offerings_by_category_list(request, cat_pk):
    category = get_object_or_404(OfferingCategory, pk=cat_pk)

    # Base queryset: tumia related_name kama ipo, vinginevyo fallback kwa field sahihi 'offering_category'
    try:
        offerings_qs = category.offerings.all()
    except AttributeError:
        offerings_qs = Offerings.objects.filter(offering_category=category)

    # Epuka N+1: tumia majina halisi ya FK zako
    offerings_qs = (
        offerings_qs
        .select_related("offering_category", "year", "collected_by", "recorded_by", "outstation")
        .order_by("-date_given", "-id")
    )

    year_param          = request.GET.get('year')
    collected_by_filter = request.GET.get('collected_by', '').strip()
    recorded_by_filter  = request.GET.get('recorded_by', '').strip()
    mass_name_filter    = request.GET.get('mass_name', '').strip()
    from_date_str       = request.GET.get('from_date', '').strip()
    to_date_str         = request.GET.get('to_date', '').strip()

    # default year -> current
    if year_param is None:
        current_year_obj = Year.objects.filter(is_current=True).first()
        year_filter = str(current_year_obj.year) if current_year_obj else ''
    else:
        year_filter = year_param

    if year_filter:
        offerings_qs = offerings_qs.filter(year__year=year_filter)

    if collected_by_filter:
        offerings_qs = offerings_qs.filter(collected_by__full_name__icontains=collected_by_filter)

    if recorded_by_filter:
        offerings_qs = offerings_qs.filter(recorded_by__full_name__icontains=recorded_by_filter)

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

    total_offerings = offerings_qs.aggregate(Sum('amount'))['amount__sum'] or 0

    context = {
        'category': category,
        'offerings': offerings_qs,
        'total_offerings': total_offerings,
        'years': Year.objects.order_by('year'),
        'collected_by_members': ChurchMember.objects.filter(status="Active"),
        'recorded_by_members': ChurchMember.objects.filter(status="Active"),
        'year_filter': year_filter,
        'collected_by_filter': collected_by_filter,
        'recorded_by_filter': recorded_by_filter,
        'mass_name_filter': mass_name_filter,
        'from_date': from_date_str,
        'to_date': to_date_str,
    }
    return render(request, 'finance/offerings_by_category_list.html', context)



# ============ General Finance Report (A, B, C, D, E, H, I, J) ============
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def finance_general_report(request):
    """
    General finance report (screen) — inategemea build_finance_report_context
    ili content yote (A–E, H, I) iwe thabiti.
    """
    ctx = build_finance_report_context(request)
    return render(request, 'finance/finance_general_report.html', ctx)


@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def finance_report_printable(request):
    """
    Printable template — inatumia context ile ile ya general report
    + flags maalum za print.
    """
    ctx = build_finance_report_context(request)
    ctx["now"] = timezone.now()      # Printed: ...
    ctx["PRINT_VIEW"] = True         # ukihitaji kubadili tabia ndani ya partials
    return render(request, "finance/print_report_printable.html", ctx)


# ============ Treasurer Flow ============
@login_required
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
                note=obj.description or ""
            )

            notify_roles(
                "Ombi Jipya la Matumizi",
                f"{request.user.get_full_name() or request.user.username} ameomba TZS {obj.amount} kwa kusudi: {obj.purpose}."
            )
            messages.success(request, "✅ Ombi limewasilishwa. Linangojea idhini ya Mwenyekiti wa Fedha.")
            return redirect("treasurer_request_list")
        messages.error(request, "⚠️ Hakikisha fomu imejazwa vizuri.")
    else:
        form = ExpenditureRequestForm()

    return render(request, "finance/treasurer_request_form.html", {"form": form})


@login_required
@parish_treasurer_required
def treasurer_request_list(request):
    qs = ExpenditureRequest.objects.filter(requested_by=request.user).order_by("-created_at")
    ctx = {
        "requests": qs,
        "total_pending": qs.filter(status=ExpenditureRequest.STATUS_PENDING).aggregate(Sum("amount"))["amount__sum"] or 0,
        "total_approved": qs.filter(status=ExpenditureRequest.STATUS_APPROVED).aggregate(Sum("amount"))["amount__sum"] or 0,
        "total_released": qs.filter(funds_released=True).aggregate(Sum("amount"))["amount__sum"] or 0,
    }
    return render(request, "finance/treasurer_request_list.html", ctx)


@login_required
@parish_treasurer_required
def treasurer_release_funds(request, pk):
    obj = get_object_or_404(ExpenditureRequest, pk=pk)
    if not obj.can_release:
        messages.error(request, "🚫 Fedha haziwezi kutolewa mpaka ombi liwe APPROVED na bado halijatolewa.")
        return redirect("treasurer_request_list")

    obj.funds_released = True
    obj.funds_released_at = timezone.now()
    obj.save()

    FinanceApprovalLog.objects.create(
        request=obj,
        action=FinanceApprovalLog.ACTION_RELEASE,
        actor=request.user,
        note="Funds released"
    )

    notify_roles("Fedha Zimetolewa", f"Fedha {obj.amount} TZS zimetolewa kwa ombi: {obj.purpose}.")
    messages.success(request, "💸 Fedha zimetolewa.")
    return redirect("treasurer_request_list")


# ============ Finance Chair Flow ============
@login_required
@finance_chair_required
def finance_chair_dashboard(request):
    qs = ExpenditureRequest.objects.select_related("requested_by", "approved_by").all()
    stats = {
        "pending": qs.filter(status=ExpenditureRequest.STATUS_PENDING).count(),
        "approved": qs.filter(status=ExpenditureRequest.STATUS_APPROVED).count(),
        "rejected": qs.filter(status=ExpenditureRequest.STATUS_REJECTED).count(),
        "sum_pending": qs.filter(status=ExpenditureRequest.STATUS_PENDING).aggregate(Sum("amount"))["amount__sum"] or 0,
        "sum_approved": qs.filter(status=ExpenditureRequest.STATUS_APPROVED).aggregate(Sum("amount"))["amount__sum"] or 0,
        "sum_released": qs.filter(funds_released=True).aggregate(Sum("amount"))["amount__sum"] or 0,
    }
    return render(request, "finance/finance_chair_dashboard.html", {"requests": qs, "stats": stats})


@login_required
@finance_chair_required
def finance_chair_request_detail(request, pk):
    obj = get_object_or_404(ExpenditureRequest, pk=pk)
    form = ChairDecisionForm(instance=obj)
    return render(
        request,
        "finance/finance_chair_request_detail.html",
        {"obj": obj, "logs": obj.logs.all(), "form": form}
    )


@login_required
@finance_chair_required
@require_POST
def finance_chair_approve(request, pk):
    try:
        with transaction.atomic():
            obj = ExpenditureRequest.objects.select_for_update().get(pk=pk)

            form = ChairDecisionForm(request.POST, instance=obj)
            if not form.is_valid():
                messages.error(request, "⚠️ Weka maoni au hakiki fomu.")
                return redirect("finance_chair_request_detail", pk=pk)

            if obj.status != ExpenditureRequest.STATUS_PENDING:
                messages.info(request, "ℹ️ Ombi hili tayari limeshathibitishwa au kukataliwa.")
                return redirect("finance_chair_request_detail", pk=pk)

            obj = form.save(commit=False)
            obj.status = ExpenditureRequest.STATUS_APPROVED
            obj.approved_by = request.user
            obj.approved_at = timezone.now()
            obj.save()

            FinanceApprovalLog.objects.create(
                request=obj,
                action=FinanceApprovalLog.ACTION_APPROVE,
                actor=request.user,
                note=obj.chair_note
            )

            amount_txt = f"{obj.amount:,.2f}"
            transaction.on_commit(lambda: notify_roles(
                "Ombi LIMEIDHINISHWA",
                f"Ombi la {amount_txt} TZS (kusudi: {obj.purpose}) limeidhinishwa na Mwenyekiti wa Fedha."
            ))

        messages.success(request, "✅ Ombi limeidhinishwa.")
        return redirect("finance_chair_request_detail", pk=obj.pk)

    except ExpenditureRequest.DoesNotExist:
        messages.error(request, "🚫 Ombi halipo.")
        return redirect("finance_chair_dashboard")


@login_required
@finance_chair_required
@require_POST
def finance_chair_reject(request, pk):
    try:
        with transaction.atomic():
            obj = ExpenditureRequest.objects.select_for_update().get(pk=pk)

            form = ChairDecisionForm(request.POST, instance=obj)
            if not form.is_valid():
                messages.error(request, "⚠️ Weka maoni au hakiki fomu.")
                return redirect("finance_chair_request_detail", pk=pk)

            if obj.status != ExpenditureRequest.STATUS_PENDING:
                messages.info(request, "ℹ️ Ombi hili tayari limeshathibitishwa au kukataliwa.")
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
                note=obj.chair_note
            )

            reason = obj.chair_note or "—"
            amount_txt = f"{obj.amount:,.2f}"
            transaction.on_commit(lambda: notify_roles(
                "Ombi LIMEKATALIWA",
                f"Ombi la {amount_txt} TZS (kusudi: {obj.purpose}) limekataliwa. Sababu: {reason}"
            ))

        messages.info(request, "ℹ️ Ombi limekataliwa.")
        return redirect("finance_chair_request_detail", pk=obj.pk)

    except ExpenditureRequest.DoesNotExist:
        messages.error(request, "🚫 Ombi halipo.")
        return redirect("finance_chair_dashboard")


# ============ All Donation Item Funds (summary over all contributions) ============
@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def all_donation_item_funds(request):
    """
    Orodhesha donations zote zilizopo chini ya kila SpecialContribution.
    Optional filter: ?year=YYYY
    """
    selected_year = request.GET.get('year')

    contributions = SpecialContribution.objects.all().order_by('name')
    years = Year.objects.all().order_by('-year')

    # Tumia fields halisi: 'date_given' na 'created_at'
    contribution_data = {}
    for contribution in contributions:
        qs = (
            DonationItemFund.objects
            .filter(contribution_type=contribution)
            .select_related('member', 'year', 'contribution_type')
        )
        if selected_year:
            qs = qs.filter(year__year=selected_year)

        qs = qs.order_by('-date_given', '-created_at', '-id')
        contribution_data[contribution] = qs

    context = {
        'contributions': contributions,
        'contribution_data': contribution_data,
        'years': years,
        'selected_year': selected_year,
        'title': 'All Donation Item Funds',
    }
    return render(request, 'finance/all_donation_item_funds.html', context)
from django.utils import timezone
from .report_context import build_finance_report_context

@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def finance_general_report(request):
    ctx = build_finance_report_context(request.GET)
    return render(request, "finance/finance_general_report.html", ctx)

@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def finance_report_printable(request):
    ctx = build_finance_report_context(request.GET)
    ctx["now"] = timezone.now()   # kwa “Printed: …”
    ctx["PRINT_VIEW"] = True
    return render(request, "finance/print_report_printable.html", ctx)
# finance/views.py
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils import timezone

# ... (code zako zingine juu)

@login_required
@user_passes_test(is_admin_or_superuser, login_url='login')
def finance_report_printable(request):
    """
    Fungua ukurasa maalum wa kuchapisha (A4) ukitumia template mpya.
    """
    ctx = build_finance_report_context(request)  # tunatumia figures zile zile za general report
    ctx["now"] = timezone.now()
    ctx["PRINT_VIEW"] = True
    return render(request, "finance/print_report_printable.html", ctx)
# finance/views.py  —  PLEDGES (Complete block)

from decimal import Decimal
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import FieldError
from django.core.paginator import Paginator
from django.db.models import Sum, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Pledge  # <<— Badilisha kama jina la model yako si "Pledge"


# ---------- Helpers ----------
def is_admin_or_superuser(user):
    return user.is_superuser or getattr(user, "is_admin", False)


from decimal import Decimal, InvalidOperation

def _to_decimal(value, default="0"):
    """Safely cast to Decimal from any input."""
    if value is None:
        return Decimal(default)
    try:
        # tumia str() kuzuia matatizo ya float binary
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal(default)

def _attach_remaining_display(items):
    """
    Ongeza attr `remaining_display` kwa kila pledge:
      - Ikiwa kuna field `remaining_amount` yenye thamani, itatumika.
      - Vinginevyo: remaining = max(0, pledge_amount - reduced_amount).
    """
    for p in items:
        total   = _to_decimal(getattr(p, "pledge_amount", None), "0")
        reduced = _to_decimal(getattr(p, "reduced_amount", None), "0")
        rem_raw = getattr(p, "remaining_amount", None)

        if rem_raw is not None:
            remaining = _to_decimal(rem_raw, "0")
        else:
            remaining = total - reduced

        # kamwe isishuke chini ya sifuri
        if remaining < 0:
            remaining = Decimal("0")

        p.remaining_display = remaining



# ---------- PLEDGE LIST (FIXED INDENT & TEMPLATE NAME) ----------
from decimal import Decimal
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.paginator import Paginator
from django.core.exceptions import FieldError
from django.db.models import Sum, Q
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_POST

from .models import Pledge


def is_admin_or_superuser(user):
    return user.is_superuser or getattr(user, "is_admin", False)


def _attach_remaining_display(items):
    for p in items:
        total = (getattr(p, "pledge_amount", None) or Decimal("0"))
        red = (getattr(p, "reduced_amount", None) or Decimal("0"))
        rem_attr = getattr(p, "remaining_amount", None)
        p.remaining_display = rem_attr if rem_attr is not None else max(Decimal("0"), total - red)


@login_required
@user_passes_test(is_admin_or_superuser, login_url="login")
def pledge_list_view(request):
    qs = Pledge.objects.all().order_by("-date_given")

    # -------- Filters --------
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
            # fallback kama una field isiyorelate (mf. member_display)
            try:
                qs = qs.filter(member_display__icontains=q_member)
            except FieldError:
                pass

    def _parse_date(s):
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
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

    # -------- Totals --------
    totals = qs.aggregate(
        total_pledge=Sum("pledge_amount"),
        total_construction=Sum("pledge_for_construction"),  # sahihi: jina la field lako
    )
    total_pledge = totals.get("total_pledge") or Decimal("0")
    total_construction = totals.get("total_construction") or Decimal("0")
    overall_total = total_pledge + total_construction

    # -------- Pagination --------
    paginator = Paginator(qs, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Onyesha remaining_display kwa items za ukurasa huu
    _attach_remaining_display(page_obj.object_list)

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
    return render(request, "finance/pledges_list.html", context)

from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.views.decorators.http import require_POST

@require_POST
@login_required
@user_passes_test(is_admin_or_superuser, login_url="login")
def pledge_reduce(request, pk):
    """
    Rekodi punguzo la ahadi (pledge).
    - Inazuia kupunguza zaidi ya kilichobaki.
    - Inaweka 'reduced_amount' na 'remaining_amount' zikiwa sahihi.
    - Ikiwa model ya PledgeReduction ipo, itaandika historia.
    - Inaheshimu ?next= au <input name="next"> kama umerudishwa kwenye ukurasa maalum.
    """
    # Next redirect destination (optional)
    next_url = (request.POST.get("next") or request.GET.get("next") or "").strip()

    # Kusoma kiasi kwa usalama (ruhusu comma au dot)
    raw = (request.POST.get("reduction_amount") or "").strip()
    # normalize: "1,234.50" au "1234,50" -> "1234.50"
    raw_norm = raw.replace(" ", "").replace(",", ".")
    try:
        amt = Decimal(raw_norm or "0")
    except (InvalidOperation, TypeError):
        amt = Decimal("0")

    if amt <= 0:
        messages.error(request, "Amount must be greater than zero.")
        return redirect(next_url or "pledge_list")

    with transaction.atomic():
        # lock row to avoid race (two users reducing at once)
        pledge = (
            Pledge.objects.select_for_update()
            .select_related("member", "year")
            .get(pk=pk)
        )

        total   = pledge.pledge_amount or Decimal("0")
        reduced = pledge.reduced_amount or Decimal("0")

        # kilichobaki kabla ya punguzo jipya
        remaining_before = (total - reduced)
        if remaining_before < 0:
            remaining_before = Decimal("0")

        if remaining_before == 0:
            messages.info(request, "This pledge is already fully cleared.")
            return redirect(next_url or "pledge_list")

        # usiruhusu kuzidisha
        if amt > remaining_before:
            amt = remaining_before
            messages.warning(request, "Amount trimmed to remaining balance.")

        # sasisha pledge
        pledge.reduced_amount = reduced + amt
        pledge.remaining_amount = max(Decimal("0"), total - pledge.reduced_amount)
        pledge.save(update_fields=["reduced_amount", "remaining_amount", "date_updated"])

        # Andika historia kama model ipo (hiari)
        try:
            from .models import PledgeReduction  # ipo kwenye models zako
            notes = (request.POST.get("reduction_notes") or "").strip()
            PledgeReduction.objects.create(
                pledge=pledge,
                amount=amt,
                notes=notes,
                created_by=getattr(request, "user", None),
            )
        except Exception:
            # Kama huna model hii au imefail, usivuruge mchakato mkuu
            pass

    # Ujumbe mzuri wa mafanikio
    def _fmt(x: Decimal) -> str:
        return f"{x:,.2f}"

    messages.success(
        request,
        f"Pledge reduction recorded: { _fmt(amt) } TZS. "
        f"Remaining: { _fmt(pledge.remaining_amount or Decimal('0')) } TZS."
    )

    return redirect(next_url or "pledge_list")
