from collections import defaultdict
from datetime import datetime, date, timedelta
import os

import pytz
from decimal import Decimal

from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import models
from django.db.models import Sum
from django.forms import modelformset_factory
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.timezone import now, localtime, make_aware
from django.utils.timesince import timesince
from django.views.generic import CreateView, ListView, UpdateView, DeleteView

from .decorators import parish_treasurer_required

from finance.utils import (
    get_offerings_data,
    get_special_contributions_data,
    get_asset_finance_data,
)
from finance.models import (
    Offerings,
    FacilityRenting,
    SpecialContribution,
    DonationItemFund,
    Category,
    Expenditure,
    OfferingCategory,
    ExpenditureRequest,
    Pledge,
    FinanceApprovalLog,
)

from finance.forms import (
    OfferingsForm,
    FacilityRentingForm,
    SpecialContributionForm,
    DonationItemFundForm,
)
from members.models import ChurchMember
from notifications.forms import NotificationForm
from notifications.models import Notification
from news.forms import NewsForm
from news.models import News, NewsMedia
from properties.forms import (
    ChurchAssetFormSet,
    ChurchAssetMediaForm,
    UpdateChurchAssetForm,
)
from properties.models import ChurchAsset, ChurchAssetMedia
from properties.utils import get_properties_radar_analysis
from settings.models import Year


# -------------------------------------------------------------------
#  GLOBAL CONSTANTS & HELPERS
# -------------------------------------------------------------------

TZ_TZ = pytz.timezone("Africa/Dar_es_Salaam")


def get_tithe_model():
    """
    Tafuta model yoyote inayoitwa 'Tithe' kwenye installed apps zote.
    Hii inazuia kubahatisha app_label.
    """
    for model in apps.get_models():
        if model.__name__ == "Tithe":
            return model
    return None


TitheModel = get_tithe_model()

if TitheModel is not None:

    class TitheForm(forms.ModelForm):
        class Meta:
            model = TitheModel
            fields = "__all__"

    TitheFormSet = modelformset_factory(
        TitheModel,
        form=TitheForm,
        extra=1,
        can_delete=True,
    )
else:
    TitheForm = None
    TitheFormSet = None


class AccountantExpenditureRequestForm(forms.ModelForm):
    """
    Expenditure Request form used by the accountant.
    It creates an ExpenditureRequest (not an Expenditure directly).
    """
    class Meta:
        model = ExpenditureRequest
        fields = ["purpose", "description", "amount"]
        widgets = {
            "purpose": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "e.g. Pay church electricity bill",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Add more details about this expense (optional)…",
                }
            ),
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "step": "0.01",
                    "placeholder": "Amount in TZS",
                }
            ),
        }



def calculate_time_since(created_at):
    """
    Helper: muda uliopita toka datetime fulani.
    """
    delta = now() - created_at

    if delta < timedelta(minutes=1):
        return "Just now"
    elif delta < timedelta(hours=1):
        minutes = delta.seconds // 60
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    elif delta < timedelta(days=1):
        hours = delta.seconds // 3600
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    elif delta < timedelta(weeks=1):
        days = delta.days
        return f"{days} day{'s' if days > 1 else ''} ago"
    elif delta < timedelta(days=30):
        weeks = delta.days // 7
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    elif delta < timedelta(days=365):
        months = delta.days // 30
        return f"{months} month{'s' if months > 1 else ''} ago"
    else:
        years = delta.days // 365
        return f"{years} year{'s' if years > 1 else ''} ago"


def time_since(past_date):
    """
    Helper kwa properties: muda uliopita toka tarehe (date/datetime).
    """
    if not past_date:
        return "N/A"

    current_date = datetime.now().date()
    if isinstance(past_date, datetime):
        past_date = past_date.date()

    days = (current_date - past_date).days

    if days < 1:
        return "Today"
    elif days == 1:
        return "Yesterday"
    elif days < 7:
        return f"{days} day{'s' if days > 1 else ''} ago"
    elif days < 30:
        weeks = days // 7
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    else:
        years = days // 365
        return f"{years} year{'s' if years > 1 else ''} ago"


def format_time_since(past_date):
    """
    Helper kwa ChurchAsset detail: muda uliopita (human readable).
    """
    if not past_date:
        return "N/A"

    if isinstance(past_date, date) and not isinstance(past_date, datetime):
        past_date = datetime.combine(past_date, datetime.min.time())
        past_date = make_aware(past_date, timezone=TZ_TZ)

    past_date = localtime(past_date, timezone=TZ_TZ)
    current_time = localtime(now(), timezone=TZ_TZ)

    time_difference = current_time - past_date
    seconds = time_difference.total_seconds()

    if seconds < 60:
        return "Just now"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    elif seconds < 86400:
        hours = int(seconds // 3600)
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    elif seconds < 604800:
        days = int(seconds // 86400)
        return f"{days} day{'s' if days > 1 else ''} ago"
    elif seconds < 2419200:
        weeks = int(seconds // 604800)
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    elif seconds < 29030400:
        months = int(seconds // 2419200)
        return f"{months} month{'s' if months > 1 else ''} ago"
    else:
        years = int(seconds // 29030400)
        return f"{years} year{'s' if years > 1 else ''} ago"


# -------------------------------------------------------------------
#  FINANCE HOME (ACCOUNTANT)
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_finance_home(request):
    """
    Finance dashboard kwa accountant / parish treasurer.
    """
    offerings_data = get_offerings_data()
    special_contributions_data = get_special_contributions_data()
    asset_finance_data = get_asset_finance_data()

    context = {
        "offerings_data": offerings_data,
        "special_contributions_data": special_contributions_data,
        "asset_finance_data": asset_finance_data,
    }
    return render(request, "accountant/finance/finance_home.html", context)


# -------------------------------------------------------------------
#  OFFERINGS – ACCOUNTANT (CBVs)
# -------------------------------------------------------------------

@method_decorator([login_required, parish_treasurer_required], name="dispatch")
class AccountantOfferingsCreateView(CreateView):
    """
    Create a new Offering (accountant / parish treasurer).
    """
    model = Offerings
    form_class = OfferingsForm
    template_name = "accountant/finance/offering_form.html"
    success_url = reverse_lazy("accountant_offerings_list")

    def form_valid(self, form):
        form.instance.created_by = self.request.user

        # Weka mwaka wa sasa
        current_year = Year.objects.filter(is_current=True).first()
        if current_year:
            form.instance.year = current_year

        response = super().form_valid(form)
        messages.success(self.request, "✅ Offering record created successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "❌ Error: Please check the form fields.")
        return super().form_invalid(form)


@method_decorator([login_required, parish_treasurer_required], name="dispatch")
class AccountantOfferingsListView(ListView):
    """
    Orodha ya Offerings kwa upande wa accountant / parish treasurer.
    """
    model = Offerings
    template_name = "accountant/finance/offerings_list.html"
    context_object_name = "offerings"
    ordering = ["-date_given"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        offerings_qs = Offerings.objects.all().order_by("-date_given")
        context["offerings"] = offerings_qs

        context["years"] = Year.objects.all()
        context["collected_by_members"] = ChurchMember.objects.filter(status="Active")
        context["recorded_by_leaders"] = ChurchMember.objects.filter(
            leader__isnull=False, status="Active"
        )
        context["total_offerings"] = (
            offerings_qs.aggregate(Sum("amount"))["amount__sum"] or 0
        )

        for offering in context["offerings"]:
            offering.time_since_created = timesince(offering.date_created, now())
            offering.time_since_updated = timesince(offering.date_updated, now())

        return context


@method_decorator([login_required, parish_treasurer_required], name="dispatch")
class AccountantOfferingsUpdateView(UpdateView):
    """
    Kuhariri Offering iliyopo.
    """
    model = Offerings
    form_class = OfferingsForm
    template_name = "accountant/finance/offering_form.html"

    def form_valid(self, form):
        offering = form.save(commit=False)
        offering.date_updated = now()
        offering.save()
        messages.success(self.request, "✅ Offering record updated successfully.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("accountant_offerings_list")


@method_decorator([login_required, parish_treasurer_required], name="dispatch")
class AccountantOfferingsDeleteView(DeleteView):
    """
    Kufuta Offering.
    """
    model = Offerings
    template_name = "accountant/finance/offerings_confirm_delete.html"
    success_url = reverse_lazy("accountant_offerings_list")

    def delete(self, request, *args, **kwargs):
        messages.success(request, "✅ Offering record deleted successfully.")
        return super().delete(request, *args, **kwargs)


# -------------------------------------------------------------------
#  TITHES / PLEDGES – ACCOUNTANT (FBVs)
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_create_multiple_tithes(request):
    """
    Create multiple tithes kwa kutumia formset.
    """
    if TitheModel is None or TitheFormSet is None:
        messages.error(
            request,
            "Model 'Tithe' au fomu zake hazijapatikana. "
            "Hakikisha model Tithe ipo kwenye project.",
        )
        return redirect("accountant_finance_home")

    if request.method == "POST":
        formset = TitheFormSet(request.POST, queryset=TitheModel.objects.none())
        if formset.is_valid():
            formset.save()
            messages.success(request, "✅ Tithes successfully created!")
            return redirect("accountant_tithe_list")
        else:
            messages.error(
                request, "❌ Formset validation failed. Please fix the errors."
            )
    else:
        formset = TitheFormSet(queryset=TitheModel.objects.none())

    return render(
        request,
        "accountant/finance/create_multiple_tithes.html",
        {"formset": formset},
    )


@login_required
@parish_treasurer_required
def accountant_create_or_update_tithe(request, tithe_id=None):
    """
    Create au update tithe moja moja.
    """
    if TitheModel is None or TitheForm is None:
        messages.error(
            request,
            "Model 'Tithe' au fomu zake hazijapatikana. "
            "Hakikisha model Tithe ipo kwenye project.",
        )
        return redirect("accountant_finance_home")

    if tithe_id:
        tithe = get_object_or_404(TitheModel, id=tithe_id)
        action = "Update Tithe"
    else:
        tithe = None
        action = "Create Tithe"

    if request.method == "POST":
        form = TitheForm(request.POST, instance=tithe)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f"✅ Tithe successfully {'updated' if tithe_id else 'created'}!",
            )
            return redirect("accountant_tithe_list")
        else:
            messages.error(request, "❌ Please correct the errors in the form.")
    else:
        form = TitheForm(instance=tithe)

    return render(
        request,
        "accountant/finance/create_or_update_tithe.html",
        {"form": form, "action": action, "tithe": tithe},
    )


@login_required
@parish_treasurer_required
def accountant_tithe_list(request):
    """
    Orodha ya tithes zote.
    """
    if TitheModel is None:
        messages.error(
            request,
            "Model 'Tithe' haijapatikana. "
            "Hakikisha umeunda model Tithe kwenye mojawapo ya apps.",
        )
        return redirect("accountant_finance_home")

    tithes = TitheModel.objects.all().order_by("-date_given")
    years = Year.objects.all().order_by("-year")

    return render(
        request,
        "accountant/finance/tithe_list.html",
        {"tithes": tithes, "years": years},
    )


@login_required
@parish_treasurer_required
def accountant_delete_tithe(request, tithe_id):
    """
    Kufuta tithe moja.
    """
    if TitheModel is None:
        messages.error(
            request,
            "Model 'Tithe' haijapatikana. "
            "Hakikisha umeunda model Tithe kwenye mojawapo ya apps.",
        )
        return redirect("accountant_finance_home")

    tithe = get_object_or_404(TitheModel, id=tithe_id)

    if request.method == "POST":
        tithe.delete()
        messages.success(request, "✅ Tithe successfully deleted!")
        return redirect("accountant_tithe_list")
    else:
        messages.warning(request, "⚠️ Are you sure you want to delete this tithe?")

    return render(
        request,
        "accountant/finance/delete_tithe.html",
        {"tithe": tithe},
    )


# -------------------------------------------------------------------
#  FACILITY RENTING – ACCOUNTANT
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_facility_renting_create(request):
    """
    Create new FacilityRenting.
    """
    if request.method == "POST":
        form = FacilityRentingForm(request.POST)
        if form.is_valid():
            renting = form.save(commit=False)
            renting.save()
            messages.success(request, "✅ Facility renting record created successfully.")
            return redirect("accountant_facility_renting_list")
        else:
            messages.error(
                request,
                "❌ Failed to create record. Please check the form fields.",
            )
    else:
        form = FacilityRentingForm()

    context = {
        "form": form,
        "title": "Create Facility Renting",
        "submit_text": "Create Record",
    }
    return render(request, "accountant/finance/facility_renting_form.html", context)


@login_required
@parish_treasurer_required
def accountant_facility_renting_update(request, pk):
    """
    Update existing FacilityRenting.
    """
    renting = get_object_or_404(FacilityRenting, pk=pk)

    if request.method == "POST":
        form = FacilityRentingForm(request.POST, instance=renting)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Facility renting record updated successfully.")
            return redirect("accountant_facility_renting_list")
        else:
            messages.error(
                request,
                "❌ Failed to update record. Please check the form fields.",
            )
    else:
        form = FacilityRentingForm(instance=renting)

    context = {
        "form": form,
        "title": "Update Facility Renting",
        "submit_text": "Update Record",
        "renting": renting,
    }
    return render(request, "accountant/finance/facility_renting_form.html", context)


@login_required
@parish_treasurer_required
def accountant_facility_renting_list(request):
    """
    Orodha ya facility rentings zote.
    """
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
    return render(request, "accountant/finance/facility_renting_list.html", context)


@login_required
@parish_treasurer_required
def accountant_facility_renting_delete(request, pk):
    """
    Futa FacilityRenting moja.
    """
    renting = get_object_or_404(FacilityRenting, pk=pk)

    if request.method == "POST":
        renting.delete()
        messages.success(request, "✅ Facility renting deleted successfully!")
        return redirect("accountant_facility_renting_list")

    return render(
        request,
        "accountant/finance/facility_renting_delete.html",
        {"renting": renting},
    )


# -------------------------------------------------------------------
#  EXPENDITURES – ACCOUNTANT (OMBIS / REQUESTS)
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_expenditure_create(request):
    """
    Accountant creates an EXPENDITURE REQUEST (ExpenditureRequest).
    This does NOT create an Expenditure record directly.
    """
    if request.method == "POST":
        form = AccountantExpenditureRequestForm(request.POST)
        if form.is_valid():
            req = form.save(commit=False)
            req.requested_by = request.user
            req.status = ExpenditureRequest.STATUS_PENDING
            req.save()

            # log submission
            FinanceApprovalLog.objects.create(
                request=req,
                action=FinanceApprovalLog.ACTION_SUBMIT,
                actor=request.user,
                note="Request submitted by accountant",
            )

            messages.success(
                request,
                "✅ Expenditure request has been sent to the Finance Chair.",
            )
            # unaweza kubaki hapa au uende kwenye list ya requests ukitaka
            return redirect("accountant_expenditure_list")
        else:
            messages.error(
                request,
                "❌ Failed to send request. Please fix the errors in the form.",
            )
    else:
        form = AccountantExpenditureRequestForm()

    context = {
        "form": form,
        "title": "Submit Expenditure Request",
        "submit_text": "Send Request",
    }
    return render(request, "accountant/finance/expenditure_form.html", context)



@login_required
@parish_treasurer_required
def accountant_expenditure_update(request, pk):
    """
    Muhasibu kuhariri ombi lake la matumizi.
    Anaweza ku-edit tu kama bado lipo PENDING.
    """
    expenditure_request = get_object_or_404(
        ExpenditureRequest,
        pk=pk,
        requested_by=request.user,
    )

    if expenditure_request.status != ExpenditureRequest.STATUS_PENDING:
        messages.error(
            request,
            "⚠️ Maombi yaliyokubaliwa au kukataliwa hayawezi kuhaririwa.",
        )
        return redirect("accountant_expenditure_list")

    if request.method == "POST":
        form = AccountantExpenditureRequestForm(
            request.POST,
            instance=expenditure_request,
        )
        if form.is_valid():
            req = form.save()
            FinanceApprovalLog.objects.create(
                request=req,
                action=FinanceApprovalLog.ACTION_SUBMIT,
                actor=request.user,
                note="Request updated by accountant",
            )
            messages.success(request, "✅ Ombi la matumizi limehaririwa vizuri.")
            return redirect("accountant_expenditure_list")
        else:
            messages.error(
                request,
                "❌ Imeshindikana kuhariri ombi. Tafadhali angalia makosa kwenye fomu.",
            )
    else:
        form = AccountantExpenditureRequestForm(instance=expenditure_request)

    context = {
        "form": form,
        "title": "Hariri Ombi la Matumizi",
        "submit_text": "Hifadhi Mabadiliko",
        "expenditure": expenditure_request,  # kwa compatibility ya template
    }
    return render(request, "accountant/finance/expenditure_form.html", context)


@login_required
@parish_treasurer_required
def accountant_expenditure_list(request):
    """
    Orodha ya OMBI LA MATUMIZI yote ya accountant huyu.
    Hapa tunaonyesha ExpenditureRequest (si Expenditure).
    """
    year_id = request.GET.get("year")
    status_filter = (request.GET.get("status") or "").upper().strip()

    years = Year.objects.all().order_by("-year")
    selected_year = None

    requests_qs = ExpenditureRequest.objects.filter(
        requested_by=request.user
    ).order_by("-created_at")

    if year_id:
        try:
            selected_year = Year.objects.get(id=year_id)
            requests_qs = requests_qs.filter(created_at__year=selected_year.year)
        except Year.DoesNotExist:
            selected_year = None

    if status_filter in {
        ExpenditureRequest.STATUS_PENDING,
        ExpenditureRequest.STATUS_APPROVED,
        ExpenditureRequest.STATUS_REJECTED,
    }:
        requests_qs = requests_qs.filter(status=status_filter)

    total_amount = requests_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")

    context = {
        "requests": requests_qs,
        "expenditures": requests_qs,  # alias kwa templates za zamani
        "years": years,
        "selected_year": selected_year,
        "status_filter": status_filter,
        "total_amount": total_amount,
        "total_expenditure": total_amount,  # alias kwa templates za zamani
    }
    return render(
        request,
        "accountant/finance/expenditure_list.html",
        context,
    )


@login_required
@parish_treasurer_required
def accountant_expenditure_list_all(request):
    """
    Taarifa ya 'Expenditures by Category'
    yenye filters (year, month, category, purpose, dates).

    Hatumtumii tena ExpenditureCategory moja kwa moja;
    tunasoma kutoka field ya Expenditure.category
    (iwe ForeignKey au CharField).
    """

    # ------------- Filters kutoka GET -------------
    year_filter = request.GET.get("year") or ""
    month_filter = request.GET.get("month") or ""
    category_filter = request.GET.get("category") or ""
    purpose_filter = request.GET.get("purpose") or ""
    from_date = request.GET.get("from_date") or ""
    to_date = request.GET.get("to_date") or ""

    # Tambua kama `category` ni ForeignKey au siyo
    category_field = Expenditure._meta.get_field("category")
    is_fk_category = isinstance(category_field, models.ForeignKey)

    # ------------- Base queryset -------------
    expenditures_qs = Expenditure.objects.select_related("year")
    if is_fk_category:
        expenditures_qs = expenditures_qs.select_related("category")
    expenditures_qs = expenditures_qs.all()

    # ------------- Filters upande wa DB -------------
    if year_filter:
        expenditures_qs = expenditures_qs.filter(year__year=str(year_filter))

    if month_filter:
        expenditures_qs = expenditures_qs.filter(month=month_filter)

    if purpose_filter:
        expenditures_qs = expenditures_qs.filter(
            expenditure_purpose__icontains=purpose_filter
        )

    if from_date:
        expenditures_qs = expenditures_qs.filter(date_taken__gte=from_date)

    if to_date:
        expenditures_qs = expenditures_qs.filter(date_taken__lte=to_date)

    if category_filter:
        if is_fk_category:
            expenditures_qs = expenditures_qs.filter(category_id=category_filter)
        else:
            expenditures_qs = expenditures_qs.filter(category=category_filter)

    # Panga kwa tarehe + pk
    expenditures_qs = expenditures_qs.order_by("date_taken", "pk")

    # Geuza kuwa list ili tufanye grouping kwa Python
    exps_list = list(expenditures_qs)

    # ------------- Overall total (Python, Decimal) -------------
    overall_sum = (
        sum((exp.expenditure_amount or Decimal("0")) for exp in exps_list)
        or Decimal("0")
    )

    # ------------- Group by category (Python) -------------
    SimpleCategory = type("SimpleCategory", (), {})  # helper class
    categories_dict = {}  # key => cat_obj

    for exp in exps_list:
        if is_fk_category:
            key = exp.category_id or 0
            label = str(exp.category) if exp.category else "No category"
        else:
            key = exp.category or ""
            label = exp.category or "No category"

        if key not in categories_dict:
            cat_obj = SimpleCategory()
            cat_obj.pk = key
            cat_obj.name = label
            cat_obj.expenditures_list = []
            cat_obj.cat_sum = Decimal("0")
            categories_dict[key] = cat_obj

        cat = categories_dict[key]
        cat.expenditures_list.append(exp)
        if exp.expenditure_amount:
            cat.cat_sum += exp.expenditure_amount

    # Panga categories kwa jina
    categories = sorted(
        categories_dict.values(),
        key=lambda c: (c.name or ""),
    )

    # ------------- Data za dropdowns -------------
    all_years = Year.objects.all().order_by("-year")

    # MONTH_CHOICES ikiwa zipo
    try:
        all_months = [m[0] for m in Expenditure.MONTH_CHOICES]
    except AttributeError:
        all_months = []

    all_categories = []
    if is_fk_category:
        # Kama category ni FK, tumia model yake halisi
        CategoryModel = category_field.remote_field.model
        all_categories = list(CategoryModel.objects.all().order_by("name"))
    else:
        # Kama category ni CharField, tengeneza “objects” rahisi zenye pk & name
        labels = (
            Expenditure.objects.order_by()
            .values_list("category", flat=True)
            .distinct()
        )
        for label in labels:
            cat_obj = SimpleCategory()
            cat_obj.pk = label
            cat_obj.name = label or "No category"
            all_categories.append(cat_obj)

    context = {
        "categories": categories,
        "overall_sum": overall_sum,
        "all_years": all_years,
        "all_months": all_months,
        "all_categories": all_categories,
        "year_filter": year_filter,
        "month_filter": month_filter,
        "category_filter": category_filter,
        "purpose_filter": purpose_filter,
        "from_date": from_date,
        "to_date": to_date,
    }
    return render(
        request,
        "accountant/finance/expenditure_list_all.html",
        context,
    )


@login_required
@parish_treasurer_required
def accountant_expenditure_delete(request, pk):
    """
    Kufuta ombi moja la matumizi (ExpenditureRequest).
    Inawezekana kufuta tu kama bado ni PENDING na ni la muhasibu huyu.
    """
    expenditure_request = get_object_or_404(
        ExpenditureRequest,
        pk=pk,
        requested_by=request.user,
    )

    if expenditure_request.status != ExpenditureRequest.STATUS_PENDING:
        messages.error(
            request,
            "⚠️ Maombi yaliyokubaliwa/kukataliwa hayawezi kufutwa.",
        )
        return redirect("accountant_expenditure_list")

    if request.method == "POST":
        FinanceApprovalLog.objects.create(
            request=expenditure_request,
            action=FinanceApprovalLog.ACTION_REJECT,
            actor=request.user,
            note="Request deleted by accountant",
        )
        expenditure_request.delete()
        messages.success(request, "✅ Ombi la matumizi limefutwa.")
        return redirect("accountant_expenditure_list")

    return render(
        request,
        "accountant/finance/expenditure_confirm_delete.html",
        {"expenditure": expenditure_request},
    )


# -------------------------------------------------------------------
#  FINANCE REPORTS – ACCOUNTANT (SUMMARY)
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_reports_home(request):
    """
    Ripoti ya kifedha:
    - Jumla ya Offerings, Special Contributions, Rentings, Expenditures
      kwa mwaka uliochaguliwa.
    """
    year_id = request.GET.get("year")
    years = Year.objects.all().order_by("-year")

    selected_year = None
    if year_id:
        try:
            selected_year = Year.objects.get(id=year_id)
        except Year.DoesNotExist:
            selected_year = None

    if not selected_year:
        selected_year = (
            Year.objects.filter(is_current=True).first()
            or Year.objects.order_by("-year").first()
        )

    offerings_qs = Offerings.objects.all()
    rentings_qs = FacilityRenting.objects.all()
    donations_qs = DonationItemFund.objects.all()
    expenditures_qs = Expenditure.objects.all()

    if selected_year:
        offerings_qs = offerings_qs.filter(year=selected_year)
        rentings_qs = rentings_qs.filter(year=selected_year)
        donations_qs = donations_qs.filter(year=selected_year)
        expenditures_qs = expenditures_qs.filter(year=selected_year)

    offerings_total = offerings_qs.aggregate(Sum("amount"))["amount__sum"] or 0
    rentings_total = rentings_qs.aggregate(Sum("amount"))["amount__sum"] or 0
    donations_total = donations_qs.aggregate(Sum("amount"))["amount__sum"] or 0
    expenditures_total = (
        expenditures_qs.aggregate(Sum("expenditure_amount"))["expenditure_amount__sum"]
        or 0
    )

    income_total = offerings_total + rentings_total + donations_total
    net_balance = income_total - expenditures_total

    monthly_expenditures = (
        expenditures_qs.values("month")
        .annotate(total=Sum("expenditure_amount"))
        .order_by("month")
    )

    context = {
        "years": years,
        "selected_year": selected_year,
        "offerings_total": offerings_total,
        "rentings_total": rentings_total,
        "donations_total": donations_total,
        "expenditures_total": expenditures_total,
        "income_total": income_total,
        "net_balance": net_balance,
        "monthly_expenditures": monthly_expenditures,
    }
    return render(request, "accountant/finance/finance_report.html", context)


# -------------------------------------------------------------------
#  SPECIAL CONTRIBUTIONS & DONATION ITEM FUNDS – ACCOUNTANT
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_special_contribution_form(request, pk=None):
    """
    Create au update SpecialContribution.
    """
    if pk:
        contribution = get_object_or_404(SpecialContribution, pk=pk)
        form = SpecialContributionForm(request.POST or None, instance=contribution)
        title = "✏️ Update Special Contribution"
        success_message = "✅ Special contribution updated successfully!"
    else:
        contribution = None
        form = SpecialContributionForm(request.POST or None)
        title = "➕ Add Special Contribution"
        success_message = "🎉 Special contribution added successfully!"

    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, success_message)
        return redirect("accountant_special_contribution_list")

    return render(
        request,
        "accountant/finance/special_contribution_form.html",
        {"form": form, "title": title, "is_update": pk is not None},
    )


@login_required
@parish_treasurer_required
def accountant_special_contribution_delete(request, pk):
    """
    Futa SpecialContribution moja.
    """
    contribution = get_object_or_404(SpecialContribution, pk=pk)

    if request.method == "POST":
        contribution.delete()
        messages.success(request, "🗑️ Special contribution deleted successfully!")
        return redirect("accountant_special_contribution_list")

    return render(
        request,
        "accountant/finance/special_contribution_delete.html",
        {"contribution": contribution},
    )


@login_required
@parish_treasurer_required
def accountant_special_contribution_list(request):
    """
    Orodha ya SpecialContributions zote.
    """
    contributions = SpecialContribution.objects.all().order_by("-date_created")

    return render(
        request,
        "accountant/finance/special_contribution_list.html",
        {"contributions": contributions},
    )


@login_required
@parish_treasurer_required
def accountant_donation_item_fund_form(request, contribution_id, pk=None):
    """
    Create / Update DonationItemFund kwa SpecialContribution fulani.
    """
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)
    instance = get_object_or_404(DonationItemFund, pk=pk) if pk else None

    if request.method == "POST":
        form = DonationItemFundForm(request.POST, instance=instance)
        if form.is_valid():
            donation_item = form.save(commit=False)
            donation_item.contribution_type = contribution
            donation_item.save()

            action = "updated" if instance else "created"
            messages.success(request, f"🎉 Donation Item Fund {action} successfully!")
            return redirect("accountant_special_contribution_list")
    else:
        form = DonationItemFundForm(instance=instance)

    return render(
        request,
        "accountant/finance/donation_item_fund_form.html",
        {"form": form, "contribution": contribution, "is_update": pk is not None},
    )


@login_required
@parish_treasurer_required
def accountant_donation_item_fund_list(request, contribution_id):
    """
    Orodha ya DonationItemFunds zote za SpecialContribution fulani.
    """
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)
    donation_items = DonationItemFund.objects.filter(
        contribution_type=contribution
    ).order_by("-id")
    years = Year.objects.all().order_by("-year")
    current_year = Year.objects.filter(is_current=True).first()

    context = {
        "contribution": contribution,
        "donation_items": donation_items,
        "years": years,
        "current_year": current_year.year if current_year else None,
    }
    return render(
        request,
        "accountant/finance/donation_item_fund_list.html",
        context,
    )


@login_required
@parish_treasurer_required
def accountant_donation_item_fund_delete(request, contribution_id, pk):
    """
    Futa DonationItemFund moja ya contribution fulani.
    """
    contribution = get_object_or_404(SpecialContribution, pk=contribution_id)
    donation_item_fund = get_object_or_404(
        DonationItemFund, pk=pk, contribution_type=contribution
    )

    if request.method == "POST":
        donation_item_fund.delete()
        messages.success(request, "🗑️ Donation Item Fund deleted successfully!")
        return redirect(
            "accountant_donation_item_fund_list", contribution_id=contribution.id
        )

    return render(
        request,
        "accountant/finance/donation_item_fund_delete.html",
        {"donation_item_fund": donation_item_fund, "contribution": contribution},
    )


@login_required
@parish_treasurer_required
def accountant_all_donation_item_funds(request):
    """
    Orodha ya DonationItemFunds zote grouped by SpecialContribution.
    """
    contributions = SpecialContribution.objects.all()
    years = Year.objects.all().order_by("-year")

    contribution_data = {
        contribution: DonationItemFund.objects.filter(
            contribution_type=contribution
        ).order_by("-created_at")
        for contribution in contributions
    }

    context = {
        "contribution_data": contribution_data,
        "contributions": contributions,
        "years": years,
        "title": "All Donation Item Funds",
    }

    return render(
        request,
        "accountant/finance/all_donation_item_funds.html",
        context,
    )


# -------------------------------------------------------------------
#  PROPERTIES – ACCOUNTANT
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_properties_home(request):
    """
    Properties dashboard kwa accountant.
    """
    properties_radar_data = get_properties_radar_analysis()

    return render(
        request,
        "accountant/properties/properties_home.html",
        {"properties_radar_data": properties_radar_data},
    )


@login_required
@parish_treasurer_required
def accountant_create_church_assets(request):
    """
    Create multiple ChurchAsset kwa formset.
    """
    if request.method == "POST":
        formset = ChurchAssetFormSet(request.POST)
        if formset.is_valid():
            saved_assets = []
            for form in formset:
                if form.cleaned_data:
                    asset = form.save()
                    saved_assets.append(asset.pk)

            request.session["saved_assets"] = saved_assets
            return redirect("accountant_upload_church_asset_media")
        else:
            messages.error(
                request,
                "Failed to save assets. Please correct the errors below.",
            )
    else:
        formset = ChurchAssetFormSet()

    return render(
        request,
        "accountant/properties/create_church_assets.html",
        {"formset": formset},
    )


@login_required
@parish_treasurer_required
def accountant_church_assets_view(request):
    """
    Orodha ya ChurchAsset zote (+ search).
    """
    search_query = request.GET.get("q", "").strip()
    search_type = request.GET.get("type", "").strip()

    church_assets = ChurchAsset.objects.all()

    if search_query:
        church_assets = church_assets.filter(name__icontains=search_query)

    if search_type:
        church_assets = church_assets.filter(asset_type=search_type)

    for asset in church_assets:
        asset.time_since_acquired = time_since(asset.acquisition_date)
        asset.time_since_created = time_since(asset.created_at)

    total_quantity = church_assets.aggregate(Sum("quantity"))["quantity__sum"] or 0
    total_value = church_assets.aggregate(Sum("value"))["value__sum"] or 0

    return render(
        request,
        "accountant/properties/church_assets_list.html",
        {
            "church_assets": church_assets,
            "total_quantity": total_quantity,
            "total_value": total_value,
            "search_query": search_query,
            "search_type": search_type,
        },
    )


@login_required
@parish_treasurer_required
def accountant_update_church_asset(request, asset_id):
    """
    Update ChurchAsset moja.
    """
    church_asset = get_object_or_404(ChurchAsset, id=asset_id)

    if request.method == "POST":
        form = UpdateChurchAssetForm(request.POST, instance=church_asset)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ Church asset updated successfully!")
            return redirect("accountant_church_assets_list")
        else:
            messages.error(
                request,
                "❌ Failed to update asset. Please correct the errors.",
            )
    else:
        form = UpdateChurchAssetForm(instance=church_asset)

    return render(
        request,
        "accountant/properties/update_church_asset.html",
        {"form": form, "church_asset": church_asset},
    )


@login_required
@parish_treasurer_required
def accountant_church_asset_detail(request, asset_id):
    """
    Detail ya ChurchAsset + media.
    """
    church_asset = get_object_or_404(ChurchAsset, id=asset_id)
    asset_media = ChurchAssetMedia.objects.filter(church_asset=church_asset)

    acquisition_since = format_time_since(church_asset.acquisition_date)
    created_since = format_time_since(church_asset.created_at)

    asset_details = {
        "📛 Name": church_asset.name,
        "📂 Type": church_asset.get_asset_type_display(),
        "🔧 Status": church_asset.get_status_display(),
        "📦 Quantity": f"{church_asset.quantity} ({church_asset.get_quantity_name_display()})",
        "💰 Value": f"{church_asset.value} TZS",
        "📅 Acquisition Date": f"{church_asset.acquisition_date} ({acquisition_since})",
        "⏳ Date Created": f"{church_asset.created_at} ({created_since})",
        "📝 Description": church_asset.description or "No description available",
    }

    return render(
        request,
        "accountant/properties/church_asset_detail.html",
        {
            "church_asset": church_asset,
            "asset_details": asset_details,
            "asset_media": asset_media,
        },
    )


@login_required
@parish_treasurer_required
def accountant_delete_church_asset(request, asset_id):
    """
    Futa ChurchAsset + media zake zote.
    """
    church_asset = get_object_or_404(ChurchAsset, id=asset_id)

    if request.method == "POST":
        asset_media = ChurchAssetMedia.objects.filter(church_asset=church_asset)
        for media in asset_media:
            if media.image:
                image_path = os.path.join(settings.MEDIA_ROOT, str(media.image))
                if os.path.exists(image_path):
                    os.remove(image_path)

        asset_media.delete()
        church_asset.delete()

        messages.success(
            request, "✅ Church Asset and all associated media deleted successfully!"
        )
        return redirect("accountant_church_assets_list")

    return render(
        request,
        "accountant/properties/church_asset_confirm_delete.html",
        {"church_asset": church_asset},
    )


@login_required
@parish_treasurer_required
def accountant_upload_additional_church_asset_media(request, asset_id):
    """
    Upload media ya ziada kwa ChurchAsset fulani.
    """
    church_asset = get_object_or_404(ChurchAsset, id=asset_id)
    existing_media = ChurchAssetMedia.objects.filter(church_asset=church_asset)

    ChurchAssetMediaFormSet = modelformset_factory(
        ChurchAssetMedia,
        form=ChurchAssetMediaForm,
        extra=1,
        can_delete=True,
    )

    if request.method == "POST":
        formset = ChurchAssetMediaFormSet(
            request.POST, request.FILES, queryset=existing_media
        )
        if formset.is_valid():
            instances = formset.save(commit=False)
            saved_count = 0

            for instance in instances:
                if instance.image:
                    instance.church_asset = church_asset
                    instance.save()
                    saved_count += 1

            if saved_count > 0:
                messages.success(
                    request, f"✅ {saved_count} media uploaded successfully!"
                )
                return redirect(
                    "accountant_church_asset_detail", asset_id=church_asset.id
                )
            else:
                messages.warning(
                    request, "⚠️ No media uploaded. Please select an image."
                )
        else:
            messages.error(
                request, "❌ Failed to upload media. Please check the form."
            )
    else:
        formset = ChurchAssetMediaFormSet(queryset=existing_media)

    return render(
        request,
        "accountant/properties/upload_additional_church_asset_media.html",
        {
            "formset": formset,
            "church_asset": church_asset,
            "existing_media": existing_media,
        },
    )


@login_required
@parish_treasurer_required
def accountant_delete_church_asset_media(request, media_id):
    """
    Futa media moja ya ChurchAsset.
    """
    if request.method == "POST":
        media = get_object_or_404(ChurchAssetMedia, id=media_id)

        if media.image:
            image_path = os.path.join(settings.MEDIA_ROOT, str(media.image))
            if os.path.exists(image_path):
                os.remove(image_path)

        media.delete()
        return JsonResponse({"success": True})

    return JsonResponse(
        {"success": False, "error": "Invalid request method"},
        status=400,
    )


@login_required
@parish_treasurer_required
def accountant_upload_church_asset_media(request):
    """
    Upload media nyingi kwa church assets (step ya pili baada ya create).
    """
    latest_assets = ChurchAsset.objects.order_by("-created_at")[:5]
    total_assets = latest_assets.count()

    if request.method == "POST":
        uploaded_files_count = 0

        for asset in latest_assets:
            files = request.FILES.getlist(f"images_{asset.id}")

            if files:
                for file in files:
                    ChurchAssetMedia.objects.create(church_asset=asset, image=file)
                    uploaded_files_count += 1

        if uploaded_files_count > 0:
            messages.success(
                request,
                f"✅ {uploaded_files_count} media files uploaded successfully!",
            )
        else:
            messages.warning(
                request,
                "⚠️ No files uploaded. Please select files to upload.",
            )

        return redirect("accountant_church_assets_list")

    return render(
        request,
        "accountant/properties/upload_church_asset_media.html",
        {"latest_assets": latest_assets, "total_assets": total_assets},
    )


# -------------------------------------------------------------------
#  NEWS – ACCOUNTANT
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_create_news_view(request, pk=None):
    """
    Create au update News na media nyingi.
    """
    news = None
    if pk:
        news = get_object_or_404(News, pk=pk)

    if request.method == "POST":
        form = NewsForm(request.POST, instance=news)
        media_types = request.POST.getlist("media_type")
        media_files = request.FILES.getlist("file")

        if form.is_valid():
            news = form.save()

            if pk:
                news.media.all().delete()

            for media_type, media_file in zip(media_types, media_files):
                if media_type and media_file:
                    NewsMedia.objects.create(
                        news=news, media_type=media_type, file=media_file
                    )

            if pk:
                messages.success(request, "✅ News post updated successfully!")
            else:
                messages.success(request, "✅ News post created successfully!")

            return redirect("accountant_news_list")
        else:
            messages.error(request, "❌ Please correct the errors in the form.")
    else:
        form = NewsForm(instance=news)

    return render(
        request,
        "accountant/news/create_news.html",
        {"form": form, "news": news},
    )


@login_required
@parish_treasurer_required
def accountant_news_list_view(request):
    """
    Orodha ya news zote (kwa accountant).
    """
    news_list = News.objects.all().order_by("-created_at")

    for item in news_list:
        item.time_since_created = calculate_time_since(item.created_at)

    return render(
        request,
        "accountant/news/news_list.html",
        {"news_list": news_list},
    )


@login_required
@parish_treasurer_required
def accountant_news_detail_view(request, pk):
    """
    Detail ya News moja + media zake.
    """
    news = get_object_or_404(News, pk=pk)
    news.time_since_created = calculate_time_since(news.created_at)

    images = news.media.filter(media_type="image")
    videos = news.media.filter(media_type="video")
    documents = news.media.filter(media_type="document")

    return render(
        request,
        "accountant/news/news_detail.html",
        {
            "news": news,
            "images": images,
            "videos": videos,
            "documents": documents,
        },
    )


@login_required
@parish_treasurer_required
def accountant_delete_news_view(request, pk):
    """
    Futa News + media zake zote.
    """
    news = get_object_or_404(News, pk=pk)

    if request.method == "POST":
        news.media.all().delete()
        news.delete()

        messages.success(
            request, "News post and all associated media deleted successfully!"
        )
        return redirect("accountant_news_list")

    return render(request, "accountant/news/delete_news.html", {"news": news})


@login_required
@parish_treasurer_required
def accountant_news_home(request):
    """
    News home kwa accountant.
    """
    return render(request, "accountant/news/news_home.html")


# -------------------------------------------------------------------
#  NOTIFICATIONS – ACCOUNTANT
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_notifications_home(request):
    """
    Notifications home kwa accountant.
    """
    return render(request, "accountant/notifications/notifications_home.html")


@login_required
@parish_treasurer_required
def accountant_create_notification(request):
    """
    Unda na tuma notifications kwa church members.
    """
    members = ChurchMember.objects.filter(status="Active")
    leaders = members.filter(leader__isnull=False)

    for member in members:
        member.passport_url = (
            member.passport.url if member.passport else "/static/images/user.png"
        )

    if request.method == "POST":
        form = NotificationForm(request.POST)
        selected_ids = list(set(request.POST.getlist("recipients")))

        if not selected_ids:
            messages.error(request, "⚠️ You must select at least one recipient.")
            return render(
                request,
                "accountant/notifications/create_notification.html",
                {"form": form, "members": members, "leaders": leaders},
            )

        if form.is_valid():
            title = form.cleaned_data["title"]
            message_text = form.cleaned_data["message"]

            recipients = ChurchMember.objects.filter(id__in=selected_ids)
            for recipient in recipients:
                Notification.objects.create(
                    title=title,
                    message=message_text,
                    church_member=recipient,
                )

            messages.success(request, "📩 Notification sent successfully!")
            return redirect("accountant_notification_list")
        else:
            messages.error(
                request,
                "⚠️ Failed to send notification. Please check the form.",
            )
    else:
        form = NotificationForm()

    return render(
        request,
        "accountant/notifications/create_notification.html",
        {"form": form, "members": members, "leaders": leaders},
    )


@login_required
@parish_treasurer_required
def load_recipients(request):
    """
    AJAX: load recipients dynamically (members/leaders).
    """
    recipient_type = request.GET.get("type", "all")
    search_query = request.GET.get("search", "").strip().lower()

    if recipient_type == "leaders":
        recipients = ChurchMember.objects.filter(
            leader__isnull=False, status="Active"
        )
    else:
        recipients = ChurchMember.objects.filter(status="Active")

    if search_query:
        recipients = recipients.filter(full_name__icontains=search_query)

    for recipient in recipients:
        recipient.passport_url = (
            recipient.passport.url if recipient.passport else "/static/images/user.png"
        )

    html = render_to_string(
        "accountant/notifications/_recipients_list.html",
        {"members": recipients},
    )
    return HttpResponse(html)


@login_required
@parish_treasurer_required
def accountant_notification_list(request):
    """
    Orodha ya notifications, grouped kwa title.
    """
    notifications = (
        Notification.objects.select_related("church_member")
        .filter(church_member__isnull=False)
        .order_by("-created_at")
    )

    grouped_notifications = defaultdict(list)

    for notification in notifications:
        time_since_text = calculate_time_since(notification.created_at)
        full_name = (
            notification.church_member.full_name
            if notification.church_member
            else "Unknown"
        )
        profile_pic = (
            notification.church_member.passport.url
            if notification.church_member and notification.church_member.passport
            else "/static/images/user.png"
        )

        grouped_notifications[notification.title].append(
            {
                "id": notification.id,
                "message": notification.message,
                "full_name": full_name,
                "profile_pic": profile_pic,
                "created_at": notification.created_at.strftime("%Y-%m-%d %H:%M"),
                "time_since": time_since_text,
            }
        )

    return render(
        request,
        "accountant/notifications/notification_list.html",
        {"grouped_notifications": dict(grouped_notifications)},
    )


@login_required
@parish_treasurer_required
def accountant_delete_notification(request, delete_type, identifier):
    """
    Futa:
    - group ya notifications kwa title (delete_type='group')
    - notification moja kwa id (delete_type='member')
    """
    if delete_type == "group":
        notifications = Notification.objects.filter(title=identifier)

        if request.method == "POST":
            if notifications.exists():
                notifications.delete()
                messages.success(
                    request,
                    f"✅ All notifications under '{identifier}' deleted successfully.",
                )
            else:
                messages.error(
                    request, f"⚠️ No notifications found under '{identifier}'."
                )
            return redirect("accountant_notification_list")

        return render(
            request,
            "accountant/notifications/confirm_delete_group.html",
            {"title": identifier},
        )

    elif delete_type == "member":
        notification = get_object_or_404(Notification, id=identifier)

        if request.method == "POST":
            notification.delete()
            messages.success(
                request, "✅ Deleted the selected notification successfully."
            )
            return redirect("accountant_notification_list")

        return render(
            request,
            "accountant/notifications/confirm_delete_member.html",
            {"notification": notification},
        )

    messages.error(request, "❌ Invalid deletion request.")
    return redirect("accountant_notification_list")


# -------------------------------------------------------------------
#  PARISH TREASURER PROFILE DETAILS
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def parish_treasurer_details(request):
    """
    Details zote za Parish Treasurer:
    - Account
    - Membership
    - Leadership
    - Certificates
    (hata kama hakuna church_member/leader bado page ifunguke)
    """
    user = request.user

    church_member = getattr(user, "church_member", None)
    leader = getattr(church_member, "leader", None) if church_member else None

    def format_boolean(value):
        return (
            '<span style="color: green; font-size: 18px;">✔️</span>'
            if value
            else '<span style="color: red; font-size: 18px;">❌</span>'
        )

    account_details = {
        "Username": user.username,
        "Email": getattr(user, "email", "") or "Not provided",
        "Phone Number": getattr(user, "phone_number", "") or "Not provided",
        "Date Created": user.date_created.strftime("%d %B %Y")
        if hasattr(user, "date_created") and user.date_created
        else "Unknown",
    }

    if church_member:
        membership_details = {
            "Full Name": church_member.full_name,
            "Member ID": church_member.member_id,
            "Date of Birth": church_member.date_of_birth,
            "Gender": church_member.gender,
            "Address": church_member.address,
            "Community": church_member.community.name
            if church_member.community
            else "Not Assigned",
            "Apostolic Movement": church_member.apostolic_movement.name
            if church_member.apostolic_movement
            else "Not Assigned",
            "Marital Status": church_member.marital_status,
            "Job": church_member.job,
            "Baptized": format_boolean(getattr(church_member, "is_baptised", False)),
            "Received First Communion": format_boolean(
                getattr(church_member, "has_received_first_communion", False)
            ),
            "Confirmed": format_boolean(
                getattr(church_member, "is_confirmed", False)
            ),
            "Married": format_boolean(getattr(church_member, "is_married", False)),
        }
    else:
        membership_details = {
            "Info": "Your account is not linked to any church member record. Please contact the system admin."
        }

    if leader:
        leadership_details = {
            "Occupation": leader.occupation,
            "Start Date": leader.start_date,
            "Committee": leader.committee,
            "Responsibilities": leader.responsibilities,
            "Education Level": leader.education_level,
            "Voluntary Service": format_boolean(leader.voluntary),
        }
    else:
        leadership_details = {
            "Info": "No leadership information found for this account. If you are Parish Treasurer, contact the system admin."
        }

    if church_member:
        certificates = {
            "Baptism Certificate": church_member.baptism_certificate.url
            if getattr(church_member, "baptism_certificate", None)
            else None,
            "First Communion Certificate": church_member.communion_certificate.url
            if getattr(church_member, "communion_certificate", None)
            else None,
            "Confirmation Certificate": church_member.confirmation_certificate.url
            if getattr(church_member, "confirmation_certificate", None)
            else None,
            "Marriage Certificate": church_member.marriage_certificate.url
            if getattr(church_member, "marriage_certificate", None)
            else None,
        }
        passport_url = (
            church_member.passport.url
            if getattr(church_member, "passport", None)
            else None
        )
    else:
        certificates = {}
        passport_url = None

    return render(
        request,
        "accountant/parish_treasurer_details.html",
        {
            "passport_url": passport_url,
            "account_details": account_details,
            "membership_details": membership_details,
            "leadership_details": leadership_details,
            "certificates": certificates,
            "has_church_member": church_member is not None,
            "has_leader": leader is not None,
        },
    )


# -------------------------------------------------------------------
#  FINANCE REPORT – ACCOUNTANT (ALL-IN-ONE)
# -------------------------------------------------------------------

@login_required
@parish_treasurer_required
def accountant_finance_report(request):
    """
    General Finance Report — All-in-One (kwa accountant).
    Template: accountant/finance/finance_report.html
    """

    year_id = request.GET.get("year")
    years = Year.objects.all().order_by("-year")

    selected_year = None
    if year_id:
        try:
            selected_year = Year.objects.get(id=year_id)
        except Year.DoesNotExist:
            selected_year = None

    if selected_year is None:
        selected_year = (
            Year.objects.filter(is_current=True).first()
            or Year.objects.order_by("-year").first()
        )

    offerings_qs = Offerings.objects.all()
    rentings_qs = FacilityRenting.objects.all()
    donations_qs = DonationItemFund.objects.all()
    expenditures_qs = Expenditure.objects.all()
    special_contributions_qs = SpecialContribution.objects.all()
    pledges_qs = Pledge.objects.all()

    if selected_year:
        offerings_qs = offerings_qs.filter(year=selected_year)
        rentings_qs = rentings_qs.filter(year=selected_year)
        donations_qs = donations_qs.filter(year=selected_year)
        expenditures_qs = expenditures_qs.filter(year=selected_year)
        pledges_qs = pledges_qs.filter(year=selected_year)
        # SpecialContribution haina 'year' – hatui-filter hapa

    offerings_total = (
        offerings_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    )
    rentings_total = (
        rentings_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    )
    donations_total = (
        donations_qs.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    )
    expenditures_total = (
        expenditures_qs.aggregate(total=Sum("expenditure_amount"))["total"]
        or Decimal("0")
    )

    income_total = offerings_total + rentings_total + donations_total
    net_balance = income_total - expenditures_total

    monthly_expenditures = (
        expenditures_qs.values("month")
        .annotate(total=Sum("expenditure_amount"))
        .order_by("month")
    )

    report_scope = (
        request.GET.get("report_scope")
        or request.GET.get("scope")
        or "year"
    )

    context = {
        "years": years,
        "selected_year": selected_year,
        "report_scope": report_scope,
        "offerings_total": offerings_total,
        "rentings_total": rentings_total,
        "donations_total": donations_total,
        "expenditures_total": expenditures_total,
        "income_total": income_total,
        "net_balance": net_balance,
        "facility_renting_total": rentings_total,
        "monthly_expenditures": monthly_expenditures,
        "offerings_qs": offerings_qs,
        "offerings": offerings_qs,
        "offer_list": offerings_qs,
        "offerings_all": offerings_qs,
        "offerings_report": offerings_qs,
        "special_contributions": special_contributions_qs,
        "special_qs": special_contributions_qs,
        "contributions": special_contributions_qs,
        "contributions_qs": special_contributions_qs,
        "donation_items": donations_qs,
        "donations": donations_qs,
        "donations_qs": donations_qs,
        "donation_funds": donations_qs,
        "expenditures": expenditures_qs,
        "exp_qs": expenditures_qs,
        "expenditures_qs": expenditures_qs,
        "facility_rentings": rentings_qs,
        "fr_qs": rentings_qs,
        "rentings": rentings_qs,
        "rentings_qs": rentings_qs,
        "pledges": pledges_qs,
        "pledges_qs": pledges_qs,
        "pledge_qs": pledges_qs,
    }

    return render(
        request,
        "accountant/finance/finance_report.html",
        context,
    )

