# accounts/views.py

from __future__ import annotations

from datetime import datetime, timezone
from functools import wraps
from typing import Optional

from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse, NoReverseMatch
from django.utils.timezone import now

from .forms import (
    LoginForm,
    AdminUpdateForm,
    AccountRequestForm,
    ForgotPasswordForm,
    AdminCreateUserForm,
)
from .models import LoginHistory, CustomUser
from .utils import authenticate_with_username_or_email, get_client_ip
from church_management_system.accounts.decorators import church_member_required
from leaders.models import Leader
from members.models import ChurchMember
from settings.models import Year

# 🔹 NEW: imports for accountant expenditure → finance app
from finance.forms import ExpenditureForm
from finance.models import Category, ExpenditureRequest


# -------------------------------------------------
# Helpers
# -------------------------------------------------
def _role(user) -> str:
    """Normalize role/user_type once."""
    return (getattr(user, "user_type", "") or "").strip().upper().replace(" ", "_")


def is_admin_or_superuser(user):
    """
    Admin-only:
    - superuser yoyote
    - au user_type == 'ADMIN' tu.
    FINANCE_CHAIR haingii hapa tena.
    """
    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    return _role(user) == "ADMIN"


def get_ignored_paths():
    """
    Paths that must NEVER be used for post-login redirection.
    Hapa tunaepuka loops na kumrudisha mtu kwenye admin bila sababu.
    """
    paths = {"/"}  # root (login)

    def _try(name):
        try:
            paths.add(reverse(name))
        except NoReverseMatch:
            pass

    for name in (
        "login",
        "request_account",
        "forgot_password",
        "public_news_list",
        "root_login",
        "admin_dashboard",  # MUHIMU: tusirudi hapa kwa last_visited_path
    ):
        _try(name)

    # Also ignore common prefixes that should never be targets
    paths.update(
        {
            "/accounts/login/",
            "/accounts/",
            "/admin/",  # redirect ya project yako → admin_dashboard
            "/accounts/admin_dashboard/",
        }
    )
    return paths


def _safe_last_path(request, last_path: str | None) -> str | None:
    """
    Return a safe last_path or None to avoid loops or unsafe redirects.
    """
    if not last_path:
        return None
    if last_path in get_ignored_paths():
        return None
    if last_path == request.path:
        return None
    return last_path


def is_senior_pastor(user):
    """
    Returns True kama user anaruhusiwa ku-access maeneo ya pastor.

    Anaweza kuwa:
      - user_type == 'PASTOR' (akaunti ya moja kwa moja ya mchungaji), AU
      - CHURCH_MEMBER/MEMBER mwenye ChurchMember Active na Leader
        mwenye occupation == 'Senior Pastor'.
    """
    if not user.is_authenticated:
        return False

    role = _role(user)

    # Akaunti maalum ya PASTOR
    if role == "PASTOR":
        return True

    # Vinginevyo lazima awe Church Member wa kawaida
    if role not in {"CHURCH_MEMBER", "MEMBER"}:
        return False

    church_member = getattr(user, "church_member", None)
    if not church_member or getattr(church_member, "status", "") != "Active":
        return False

    leader = getattr(church_member, "leader", None)
    if not leader:
        return False

    return (leader.occupation or "").strip() == "Senior Pastor"


# ✅ NEW: Finance Chair checker (supports user_type OR leader occupation)
def is_finance_chairperson(user) -> bool:
    """
    True kama huyu user ni Finance Chair.
    Anaweza kuwa:
      - user_type == FINANCE_CHAIR
      - au CHURCH_MEMBER/MEMBER ambaye ni Leader Active na occupation yake ina Finance Chair
    """
    if not user.is_authenticated:
        return False

    role = _role(user)

    # 1) Account ya moja kwa moja
    if role == "FINANCE_CHAIR":
        return True

    # 2) Kama ni church member mwenye leader occupation
    if role not in {"CHURCH_MEMBER", "MEMBER"}:
        return False

    cm = getattr(user, "church_member", None)
    if not cm or getattr(cm, "status", "") != "Active":
        return False

    leader = getattr(cm, "leader", None)
    if not leader:
        return False

    occ = (getattr(leader, "occupation", "") or "").strip().lower()
    # examples: "Finance Chairperson", "Finance Chair", "Chairperson Finance"
    return ("finance" in occ) and ("chair" in occ)


def can_view_leaders_members_and_news(user):
    """
    Ruhusu hawa waone Leaders/Members/News dashboards:
    - Superuser
    - ADMIN
    - PASTOR
    - SECRETARY
    - EVANGELIST
    - FINANCE_CHAIR (viewer)
    """
    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return True

    role = _role(user)
    if role in {"ADMIN", "PASTOR", "SECRETARY", "EVANGELIST", "FINANCE_CHAIR"}:
        return True

    # pia kama ni CHURCH_MEMBER lakini leader occupation ni Finance Chairperson
    return is_finance_chairperson(user)


# -------------------------------------------------
# ✅ YEAR HELPER (FIX)
# -------------------------------------------------
def ensure_current_year_entry() -> Year:
    """
    ✅ Fix ya ValidationError:
    Usifanye 'old current year' kuwa False na ku-save (clean() inakata).
    Badala yake:
      1) hakikisha year ya system ipo na ni current
      2) zima zingine kwa bulk update (bypass clean)
    """
    current_system_year = now().year

    with transaction.atomic():
        target, _ = Year.objects.get_or_create(
            year=current_system_year,
            defaults={"is_current": True},
        )

        if not target.is_current:
            target.is_current = True
            target.save(update_fields=["is_current"])

        # zima wengine (bulk update — haiiti clean())
        Year.objects.exclude(pk=target.pk).filter(is_current=True).update(is_current=False)

    return target


# -------------------------------------------------
# Finance role helpers
# -------------------------------------------------
def is_finance_editor(user):
    """
    Ana ruhusa ya ku-create/edit/delete vitu vya fedha.
    Accountant / Parish Treasurer / Treasurer (na superuser).
    """
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True

    role = _role(user)
    return role in {"ACCOUNTANT", "PARISH_TREASURER", "TREASURER"}


def is_finance_chair(user):
    """
    Mwenyekiti wa fedha – ana ruhusa ya kusoma kila kitu na ku-approve tu.
    ✅ Sasa anatambulika pia kwa leader occupation (Finance Chairperson).
    Superuser tumeamua asiingie hapa ili abaki kwenye admin_dashboard.
    """
    if not user.is_authenticated:
        return False

    if user.is_superuser:
        return False

    return is_finance_chairperson(user)


def is_finance_viewer(user):
    """
    Wote wa fedha wanaoweza KUONA data za fedha:
    - Accountant, Parish Treasurer, Treasurer, Finance Chair.
    """
    return is_finance_editor(user) or is_finance_chair(user)


# 🔹 NEW: gate maalum kwa views za Accountant kwenye fedha
def accountant_gate(view_func):
    """
    Ruhusu tu:
      - Accountant
      - Treasurer
      - Parish Treasurer
      - au superuser
    kutumia view za kifedha za upande wa accountant (kama kuandika expenditure).
    """

    @wraps(view_func)
    @login_required(login_url="login")
    def _wrapped(request, *args, **kwargs):
        if not is_finance_editor(request.user):
            messages.error(
                request,
                "You do not have permission to access this accountant page.",
            )
            return handle_user_redirection(request.user)
        return view_func(request, *args, **kwargs)

    return _wrapped


def handle_user_redirection(user):
    """
    Redirect user to the appropriate dashboard based on their assigned role.
    """
    role = _role(user)

    # 1️⃣ Superuser → admin_dashboard kila mara
    if user.is_superuser:
        return redirect("admin_dashboard")

    # 2️⃣ Admin
    if role == "ADMIN":
        return redirect("admin_dashboard")

    # 3️⃣ Pastor / Senior Pastor
    if is_senior_pastor(user):
        return redirect("pastor_dashboard")

    # 4️⃣ Evangelist
    if role == "EVANGELIST":
        return redirect("evangelist_dashboard")

    # 5️⃣ Secretary
    if role == "SECRETARY":
        return redirect("secretary_dashboard")

    # 6️⃣ Finance Chair → DASHBOARD YA FINANCE APP
    # (hii route inatakiwa iwepo kwenye finance app)
    if role == "FINANCE_CHAIR" or is_finance_chairperson(user):
        return redirect("finance_chair_dashboard")

    # 7️⃣ Accountant / Parish Treasurer / Treasurer
    if role in {"TREASURER", "ACCOUNTANT", "PARISH_TREASURER"}:
        return redirect("accountant_dashboard")

    # 8️⃣ Chairperson (wa kawaida wa kanisa)
    if role == "CHAIRPERSON":
        return redirect("member_dashboard")

    # 9️⃣ Church Member (wa kawaida) – check kama ni kiongozi
    if role in {"MEMBER", "CHURCH_MEMBER"}:
        church_member = getattr(user, "church_member", None)
        leader = getattr(church_member, "leader", None) if church_member else None

        if leader:
            occ = (leader.occupation or "").strip()

            if occ == "Senior Pastor":
                return redirect("pastor_dashboard")

            if occ == "Evangelist":
                return redirect("evangelist_dashboard")

            if occ == "Parish Council Secretary":
                return redirect("secretary_dashboard")

            # ✅ FIX: Finance Chairperson → finance chair dashboard
            if occ == "Finance Chairperson":
                return redirect("finance_chair_dashboard")

            if occ == "Parish Treasurer":
                return redirect("accountant_dashboard")

        return redirect("member_dashboard")

    return redirect("login")


def time_since(dt):
    """Humanized time since a datetime in UTC."""
    now_utc = datetime.now(timezone.utc)
    delta = now_utc - dt
    if delta.days > 365:
        years = delta.days // 365
        return f"{years} year{'s' if years > 1 else ''} ago"
    if delta.days > 30:
        months = delta.days // 30
        return f"{months} month{'s' if months > 1 else ''} ago"
    if delta.days > 0:
        return f"{delta.days} day{'s' if delta.days > 1 else ''} ago"
    if delta.seconds > 3600:
        hours = delta.seconds // 3600
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    if delta.seconds > 60:
        minutes = delta.seconds // 60
        return f"{minutes} minute{'s' if minutes > 1 else ''} ago"
    return "Just now"


# -------------------------------------------------
# Auth Views
# -------------------------------------------------
def login_view(request):
    if request.user.is_authenticated:
        request.session.pop("last_visited_path", None)
        return handle_user_redirection(request.user)

    form = LoginForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        username_or_email = form.cleaned_data["username"]
        password = form.cleaned_data["password"]

        user = authenticate_with_username_or_email(username_or_email, password)
        if user is not None:
            if not user.is_superuser and _role(user) == "CHURCH_MEMBER":
                if (
                    not hasattr(user, "church_member")
                    or getattr(user.church_member, "status", "Inactive") != "Active"
                ):
                    messages.error(
                        request,
                        "❌ Your account is inactive. Contact admin for assistance.",
                    )
                    return render(request, "accounts/login.html", {"form": form})

            login(request, user)

            LoginHistory.objects.create(
                user=user,
                ip_address=get_client_ip(request),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
            )

            last_path = _safe_last_path(
                request, request.session.pop("last_visited_path", None)
            )
            if last_path:
                return redirect(last_path)

            return handle_user_redirection(user)

        messages.error(request, "❌ Invalid username/email or password.")

    request.session.pop("last_visited_path", None)
    return render(request, "accounts/login.html", {"form": form})


@login_required
def logout_view(request):
    user = request.user
    LoginHistory.objects.filter(user=user).delete()
    logout(request)
    request.session.flush()
    return redirect("login")


# -------------------------------------------------
# Dashboards
# -------------------------------------------------
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def admin_dashboard(request):
    """
    Admin dashboard.
    ✅ Ensure current year safely (no ValidationError).
    """
    ensure_current_year_entry()

    from .utils import (
        get_general_finance_analysis,
        get_general_sacraments_analysis,
        get_general_properties_analysis,
        get_account_completion_analysis,
        get_leaders_distribution_analysis,
        get_members_distribution_analysis,
        get_general_data_analysis,
    )

    context = {
        "general_finance_data": get_general_finance_analysis(),
        "general_sacraments_data": get_general_sacraments_analysis(),
        "general_properties_data": get_general_properties_analysis(),
        "account_completion_data": get_account_completion_analysis(request.user),
        "leaders_distribution_data": get_leaders_distribution_analysis(),
        "members_distribution_data": get_members_distribution_analysis(),
        "general_data_analysis": get_general_data_analysis(),
    }
    return render(request, "accounts/admin_dashboard.html", context)


@login_required(login_url="login")
def secretary_dashboard(request):
    ensure_current_year_entry()

    from .utils import (
        get_general_sacraments_analysis,
        get_general_properties_analysis,
        get_leaders_distribution_analysis,
        get_members_distribution_analysis,
    )

    context = {
        "general_sacraments_data": get_general_sacraments_analysis(),
        "general_properties_data": get_general_properties_analysis(),
        "leaders_distribution_data": get_leaders_distribution_analysis(),
        "members_distribution_data": get_members_distribution_analysis(),
    }
    return render(request, "accounts/secretary_dashboard.html", context)


@login_required(login_url="login")
def accountant_dashboard(request):
    """
    Accountant dashboard (DEV mode).
    ✅ Ensure current year safely (no ValidationError).
    """
    ensure_current_year_entry()

    from .utils import (
        get_general_finance_analysis,
        get_general_sacraments_analysis,
        get_general_properties_analysis,
        get_account_completion_analysis,
        get_leaders_distribution_analysis,
        get_members_distribution_analysis,
        get_general_data_analysis,
    )

    context = {
        "general_finance_data": get_general_finance_analysis(),
        "general_sacraments_data": get_general_sacraments_analysis(),
        "general_properties_data": get_general_properties_analysis(),
        "account_completion_data": get_account_completion_analysis(request.user),
        "leaders_distribution_data": get_leaders_distribution_analysis(),
        "members_distribution_data": get_members_distribution_analysis(),
        "general_data_analysis": get_general_data_analysis(),
    }

    return render(request, "accounts/accountant_dashboard.html", context)


@login_required(login_url="login")
@user_passes_test(is_senior_pastor, login_url="login")
def pastor_dashboard(request):
    ensure_current_year_entry()

    from .utils import (
        get_general_finance_analysis,
        get_general_sacraments_analysis,
        get_general_properties_analysis,
        get_account_completion_analysis,
        get_leaders_distribution_analysis,
        get_members_distribution_analysis,
        get_general_data_analysis,
    )

    context = {
        "general_finance_data": get_general_finance_analysis(),
        "general_sacraments_data": get_general_sacraments_analysis(),
        "general_properties_data": get_general_properties_analysis(),
        "account_completion_data": get_account_completion_analysis(request.user),
        "leaders_distribution_data": get_leaders_distribution_analysis(),
        "members_distribution_data": get_members_distribution_analysis(),
        "general_data_analysis": get_general_data_analysis(),
    }
    return render(request, "accounts/pastor_dashboard.html", context)


@login_required(login_url="login")
def evangelist_dashboard(request):
    ensure_current_year_entry()

    from .utils import (
        get_general_finance_analysis,
        get_general_sacraments_analysis,
        get_general_properties_analysis,
        get_account_completion_analysis,
        get_leaders_distribution_analysis,
        get_members_distribution_analysis,
        get_general_data_analysis,
    )

    context = {
        "general_finance_data": get_general_finance_analysis(),
        "general_sacraments_data": get_general_sacraments_analysis(),
        "general_properties_data": get_general_properties_analysis(),
        "account_completion_data": get_account_completion_analysis(request.user),
        "leaders_distribution_data": get_leaders_distribution_analysis(),
        "members_distribution_data": get_members_distribution_analysis(),
        "general_data_analysis": get_general_data_analysis(),
    }
    return render(request, "accounts/evangelist_dashboard.html", context)


@login_required
def member_dashboard(request):
    return render(request, "accounts/member_dashboard.html")


# -------------------------------------------------
# ✅ Finance Chair Details (NEW)
# -------------------------------------------------
@login_required(login_url="login")
def finance_chair_details(request):
    """
    Details page ya Finance Chair.
    Inafanya kazi kama:
      - user_type == FINANCE_CHAIR
      - au CHURCH_MEMBER/MEMBER + leader occupation Finance Chairperson
    """
    user = request.user

    if not (user.is_superuser or is_finance_chairperson(user)):
        raise PermissionDenied("Access denied: Finance Chair only.")

    cm = getattr(user, "church_member", None)
    leader = getattr(cm, "leader", None) if cm else None

    def s(v):
        return v if v not in (None, "") else "----"

    def fmt_bool(val):
        return (
            '<span style="color: green; font-size: 18px;">✅</span>'
            if val
            else '<span style="color: red; font-size: 18px;">❌</span>'
        )

    passport_url = None
    if cm and getattr(cm, "passport", None):
        passport_url = cm.passport.url

    account_details = {
        "Username": s(getattr(user, "username", None)),
        "Email": s(getattr(user, "email", None)),
        "Phone Number": s(getattr(user, "phone_number", None)),
        "Role": s(getattr(user, "user_type", None)),
        "Date Created": user.date_joined.strftime("%d %B %Y") if getattr(user, "date_joined", None) else "----",
    }

    membership_details = {}
    if cm:
        outstation_name = (
            cm.cell.outstation.name
            if getattr(cm, "cell", None) and getattr(cm.cell, "outstation", None)
            else "----"
        )
        membership_details = {
            "Full Name": s(getattr(cm, "full_name", None)),
            "Member ID": s(getattr(cm, "member_id", None)),
            "Gender": s(getattr(cm, "gender", None)),
            "Phone Number": s(getattr(cm, "phone_number", None)),
            "Email": s(getattr(cm, "email", None)),
            "Address": s(getattr(cm, "address", None)),
            "Outstation": s(outstation_name),
            "Cell": s(getattr(getattr(cm, "cell", None), "name", None)),
            "Baptized": fmt_bool(getattr(cm, "is_baptised", False)),
            "Confirmed": fmt_bool(getattr(cm, "is_confirmed", False)),
            "Marital Status": s(getattr(cm, "marital_status", None)),
        }

    leadership_details = {}
    if leader:
        leadership_details = {
            "Occupation": s(getattr(leader, "occupation", None)),
            "Start Date": leader.start_date.strftime("%d %B %Y") if getattr(leader, "start_date", None) else "----",
            "Responsibilities": s(getattr(leader, "responsibilities", None)),
            "Time in Service": s(getattr(leader, "time_in_service", None)),
            "Outstation Assignment": s(getattr(getattr(leader, "outstation", None), "name", None)),
        }

    return render(
        request,
        "accounts/finance_chair_details.html",
        {
            "passport_url": passport_url,
            "account_details": account_details,
            "membership_details": membership_details,
            "leadership_details": leadership_details,
        },
    )


# ======================
# 📦 BOX VIEWS FROM ACCOUNTANT DASHBOARD
# ======================
@login_required(login_url="login")
def accountant_finance_home(request):
    return redirect("finance_home")


@login_required(login_url="login")
def accountant_properties_home(request):
    return redirect("properties_home")


@login_required(login_url="login")
def accountant_news_home(request):
    return redirect("news_home")


@login_required(login_url="login")
def accountant_notifications_home(request):
    return redirect("notifications_home")


@login_required(login_url="login")
def parish_treasurer_details(request):
    user = request.user
    member = getattr(user, "church_member", None)
    return render(
        request,
        "accounts/parish_treasurer_details.html",
        {"user": user, "member": member},
    )


@accountant_gate
def accountant_expenditure_create(request, category_pk=None):
    category = None
    if category_pk is not None:
        category = Category.objects.filter(pk=category_pk).first()

    if request.method == "POST":
        form = ExpenditureForm(request.POST, request.FILES)
        if form.is_valid():
            action = request.POST.get("submit_action", "save_only")

            if action == "save_and_send":
                cd = form.cleaned_data
                purpose = cd.get("expenditure_purpose") or ""
                amount = cd.get("expenditure_amount")
                year = cd.get("year")
                month = cd.get("month")
                date_taken = cd.get("date_taken")
                notes = cd.get("notes")

                details = []
                if category:
                    details.append(f"Category: {category.name}")
                if year:
                    details.append(f"Year: {year}")
                if month:
                    details.append(f"Month: {month}")
                if date_taken:
                    details.append(f"Date taken: {date_taken}")
                if notes:
                    details.append(f"Accountant notes: {notes}")

                description = "\n".join(details)

                ExpenditureRequest.objects.create(
                    purpose=purpose,
                    amount=amount,
                    description=description,
                    requested_by=request.user,
                )

                messages.success(
                    request,
                    "Expenditure request has been sent to the Finance Chair for approval.",
                )
                return redirect("accountant_expenditure_create")

            else:
                exp_obj = form.save(commit=False)

                if category and not getattr(exp_obj, "category_id", None):
                    exp_obj.category = category

                exp_obj.save()

                messages.success(request, "Expenditure has been saved successfully.")

                if getattr(exp_obj, "category_id", None):
                    return redirect(
                        "category_expenditure_list",
                        category_pk=exp_obj.category_id,
                    )
                return redirect("expenditure_list_all")

        else:
            messages.error(request, "Please correct the errors below.")
    else:
        initial = {"date_taken": now().date()}
        if category:
            initial["category"] = category
        form = ExpenditureForm(initial=initial)

    context = {
        "form": form,
        "title": "Record Expenditure",
        "submit_text": "Save Expenditure Only",
        "category": category,
    }
    return render(request, "accountant/expenditure_form.html", context)


# -------------------------------------------------
# Profile Picture Upload/Remove
# -------------------------------------------------
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def upload_profile_picture(request):
    if request.method == "POST":
        uploaded_file = request.FILES.get("cameraInput") or request.FILES.get("fileInput")
        if uploaded_file:
            request.user.profile_picture.save(uploaded_file.name, uploaded_file, save=True)
            messages.success(request, "✅ Profile picture uploaded successfully!")
            return redirect("admin_dashboard")
        messages.error(request, "❌ No file uploaded. Please select a file and try again.")
    return render(request, "accounts/upload_profile_picture.html")


@login_required
def pastor_upload_profile_picture(request):
    if request.method == "POST":
        uploaded_file = request.FILES.get("cameraInput") or request.FILES.get("fileInput")
        if uploaded_file:
            request.user.profile_picture.save(uploaded_file.name, uploaded_file, save=True)
            messages.success(request, "✅ Profile picture uploaded successfully!")
            return redirect("pastor_dashboard")
        messages.error(request, "❌ No file uploaded. Please select a file and try again.")
    return render(request, "accounts/pastor_upload_profile_picture.html")


@login_required
def evangelist_upload_profile_picture(request):
    if request.method == "POST":
        uploaded_file = request.FILES.get("cameraInput") or request.FILES.get("fileInput")
        if uploaded_file:
            request.user.profile_picture.save(uploaded_file.name, uploaded_file, save=True)
            messages.success(request, "✅ Profile picture uploaded successfully!")
            return redirect("evangelist_dashboard")
        messages.error(request, "❌ No file uploaded. Please select a file and try again.")
    return render(request, "accounts/evangelist_upload_profile_picture.html")


@login_required
def secretary_upload_profile_picture(request):
    if request.method == "POST":
        uploaded_file = request.FILES.get("cameraInput") or request.FILES.get("fileInput")
        if uploaded_file:
            request.user.profile_picture.save(uploaded_file.name, uploaded_file, save=True)
            messages.success(request, "✅ Profile picture uploaded successfully!")
            return redirect("secretary_dashboard")
        messages.error(request, "❌ No file uploaded. Please select a file and try again.")
    return render(request, "accounts/secretary_upload_profile_picture.html")


@login_required
def accountant_upload_profile_picture(request):
    if request.method == "POST":
        uploaded_file = request.FILES.get("cameraInput") or request.FILES.get("fileInput")
        if uploaded_file:
            request.user.profile_picture.save(uploaded_file.name, uploaded_file, save=True)
            messages.success(request, "✅ Profile picture uploaded successfully!")
            return redirect("accountant_dashboard")
        messages.error(request, "❌ No file uploaded. Please select a file and try again.")
    return render(request, "accounts/accountant_upload_profile_picture.html")


@login_required
@church_member_required
def member_upload_profile_picture(request):
    if request.method == "POST":
        uploaded_file = request.FILES.get("cameraInput") or request.FILES.get("fileInput")
        if uploaded_file:
            request.user.profile_picture.save(uploaded_file.name, uploaded_file, save=True)
            messages.success(request, "📸 Profile picture uploaded successfully!")
            return redirect("member_dashboard")
        messages.error(request, "⚠️ No file uploaded. Please select a file and try again.")
    return render(request, "accounts/member_upload_profile_picture.html")


@login_required
@church_member_required
def member_remove_profile_picture(request):
    if request.method == "POST":
        user = request.user
        if user.profile_picture:
            user.profile_picture.delete()
            user.profile_picture = None
            user.save()
            return JsonResponse({"success": True})
        return JsonResponse({"error": "⚠️ No profile picture found."}, status=400)
    return JsonResponse({"error": "⚠️ Invalid request method."}, status=400)


@login_required
def remove_profile_picture(request):
    if request.method == "POST":
        user = request.user
        if user.profile_picture:
            user.profile_picture.delete()
            user.profile_picture = None
            user.save()
            return JsonResponse({"success": True})
        return JsonResponse({"error": "No profile picture found"}, status=400)
    return JsonResponse({"error": "Invalid request"}, status=400)


# -------------------------------------------------
# Superuser/Admin Profile & Update
# -------------------------------------------------
@login_required
@user_passes_test(is_admin_or_superuser)
def superuser_detail_view(request):
    user = request.user
    profile_picture_url = user.profile_picture.url if user.profile_picture else None
    superuser_details = [
        ("📛 Username", user.username),
        ("📧 Email", user.email if user.email else "N/A"),
        ("📞 Phone Number", user.phone_number),
        ("🛠 User Type", dict(user.USER_TYPES).get(user.user_type, "Unknown Role")),
        ("📅 Date Created", user.date_created),
    ]
    return render(
        request,
        "accounts/superuser_detail.html",
        {
            "user": user,
            "profile_picture_url": profile_picture_url,
            "superuser_details": superuser_details,
        },
    )


@login_required
@user_passes_test(is_admin_or_superuser)
def admin_update_view(request):
    user = request.user
    if request.method == "POST":
        form = AdminUpdateForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            user = form.save()
            if form.cleaned_data.get("password"):
                update_session_auth_hash(request, user)
            messages.success(request, "Profile updated successfully!")
            return redirect("superuser_detail")
        else:
            messages.error(request, "Error updating profile. Please check the form.")
    else:
        form = AdminUpdateForm(instance=user)
    return render(request, "accounts/admin_update.html", {"form": form})


# -------------------------------------------------
# Account Request / Forgot Password (Member)
# -------------------------------------------------
def request_account(request):
    form = AccountRequestForm()
    member_id_valid = False
    display_message = None

    if request.method == "POST":
        if "validate_id" in request.POST:
            member_id = request.POST.get("member_id", "").strip()
            try:
                church_member = ChurchMember.objects.get(member_id=member_id)
                leader = Leader.objects.filter(church_member=church_member).first()
                member_id_valid = True
                display_message = f"✅ Well done, we identify you as {church_member.full_name}."
                if leader:
                    display_message = f"✅ You are a leader: {leader.occupation} ({church_member.full_name})."

                form = AccountRequestForm(
                    initial={"member_id": member_id, "email": church_member.email or ""}
                )
            except ChurchMember.DoesNotExist:
                messages.error(
                    request,
                    "❌ The system does not identify you. Please contact the admin at +255767972343.",
                )
                return render(request, "accounts/request_account.html", {"form": form})

        elif "submit_account" in request.POST:
            form = AccountRequestForm(request.POST)
            if form.is_valid():
                church_member = form.cleaned_data["member_id"]
                email = form.cleaned_data["email"]
                username = form.cleaned_data["username"]
                password = form.cleaned_data["password"]

                user = CustomUser.objects.create_user(
                    username=username,
                    email=email,
                    phone_number=church_member.phone_number,
                    user_type="CHURCH_MEMBER",
                    church_member=church_member,
                )
                user.set_password(password)
                user.save()

                messages.success(
                    request,
                    f"🎉 Account successfully created for {church_member.full_name}. You can now log in.",
                )
                return redirect("login")
            else:
                messages.error(request, "❌ Please fix the errors below.")

    return render(
        request,
        "accounts/request_account.html",
        {
            "form": form,
            "member_id_valid": member_id_valid,
            "display_message": display_message,
        },
    )


def forgot_password(request):
    form = ForgotPasswordForm()
    member_id_valid = False
    display_message = None

    if request.method == "POST":
        if "validate_id" in request.POST:
            member_id = request.POST.get("member_id", "").strip()
            try:
                church_member = ChurchMember.objects.get(member_id=member_id)
                user = CustomUser.objects.filter(church_member=church_member).first()

                if user:
                    member_id_valid = True
                    previous_username = user.username
                    previous_password = "(Hidden for security reasons)"
                    display_message = (
                        f"✅ Well done! We identified you as {church_member.full_name}. "
                        f"🔑 Previous Username: {previous_username} "
                        f"🔒 Previous Password: {previous_password} "
                        f"Fill the form below to set new credentials."
                    )
                    form = ForgotPasswordForm(initial={"member_id": member_id})
                else:
                    messages.error(
                        request,
                        "❌ This member does not have an account. Please request an account first.",
                    )
                    return render(request, "accounts/forgot_password.html", {"form": form})

            except ChurchMember.DoesNotExist:
                messages.error(
                    request,
                    "❌ The system does not recognize this ID. Please contact admin at +255767972343.",
                )
                return render(request, "accounts/forgot_password.html", {"form": form})

        elif "submit_reset" in request.POST:
            form = ForgotPasswordForm(request.POST)
            if form.is_valid():
                church_member = form.cleaned_data["member_id"]
                new_username = form.cleaned_data["new_username"]
                new_password = form.cleaned_data["new_password"]

                user = CustomUser.objects.get(church_member=church_member)
                user.username = new_username
                user.set_password(new_password)
                user.save()

                messages.success(
                    request,
                    f"🎉 Password reset successfully for {church_member.full_name}. You can now log in.",
                )
                return redirect("login")
            else:
                messages.error(request, "❌ Please fix the errors below.")

    return render(
        request,
        "accounts/forgot_password.html",
        {
            "form": form,
            "member_id_valid": member_id_valid,
            "display_message": display_message,
        },
    )


# -------------------------------------------------
# ✅ Admin Create & Manage Users
# -------------------------------------------------
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def create_user_view(request):
    if request.method == "POST":
        form = AdminCreateUserForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "✅ New user account created successfully!")
            return redirect("user_list_view")
        messages.error(request, "⚠️ Please correct the errors below.")
    else:
        form = AdminCreateUserForm()
    return render(request, "accounts/create_user.html", {"form": form})


@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def user_list_view(request):
    users = CustomUser.objects.all().order_by("-date_created")
    return render(request, "accounts/user_list.html", {"users": users})


# -------------------------------------------------
# 🌐 GLOBAL 403 HANDLER
# -------------------------------------------------
def custom_permission_denied_view(request, exception=None):
    if not request.user.is_authenticated:
        messages.error(request, "⚠️ Tafadhali login kwanza.")
        return redirect("login")

    messages.error(
        request,
        "🚫 Huna ruhusa ya kufungua ukurasa huu. Tafadhali tumia akaunti yenye ruhusa au wasiliana na admin.",
    )
    return handle_user_redirection(request.user)

from __future__ import annotations

from decimal import Decimal
from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import DecimalField, ExpressionWrapper, F, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date


# =========================
# HELPERS (robust)
# =========================
def _pick_field(model, candidates: list[str]) -> str | None:
    names = {f.name for f in model._meta.get_fields()}
    for c in candidates:
        if c in names:
            return c
    return None


def _parse_any_date(s: str | None):
    if not s:
        return None

    d = parse_date(s)  # YYYY-MM-DD
    if d:
        return d

    for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%m-%d-%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return None


# =========================
# MEMBER (WASHIRIKA) VIEWS
# =========================
@login_required
def member_details(request):
    return render(request, "logged_member_details.html")


@login_required
def member_posts(request):
    # Posts kwa mfumo wako ni page ya News list
    return render(request, "member_news_list.html")


@login_required
def member_tithe_history(request):
    return render(request, "member_tithes.html")


@login_required
def member_help(request):
    return render(request, "member_help.html")


@login_required
def member_notifications(request):
    return render(request, "member_notifications.html")


def public_page(request):
    return render(request, "public_chatbot.html")


# =========================
# MEMBER PLEDGES (LIST + CREATE + DETAIL)
# =========================
try:
    from finance.models import Pledge, PledgePayment
except Exception:
    from church_management_system.accounts.models import Pledge, PledgePayment  # type: ignore


@login_required
def member_pledges(request):
    """
    ✅ Member anaona pledge zake + progress (paid/remaining).
    ❌ Member hawezi kuongeza payments; payments zinawekwa na muhasibu/mwenyekiti.
    """
    cm = getattr(request.user, "church_member", None)
    if not cm:
        messages.error(request, "Account hii haijaunganishwa na Church Member. Wasiliana na Admin.")
        return redirect("member_dashboard")

    member_field = _pick_field(Pledge, ["member", "church_member"])
    amount_field = _pick_field(Pledge, ["pledge_amount", "amount"])
    date_field = _pick_field(Pledge, ["date_given", "created_at", "date"])

    if not member_field or not amount_field:
        messages.error(request, "Pledge model haina fields sahihi (member/amount).")
        return redirect("member_dashboard")

    payment_total_sq = (
        PledgePayment.objects.filter(pledge_id=OuterRef("pk"))
        .values("pledge_id")
        .annotate(total=Sum("amount"))
        .values("total")[:1]
    )

    qs = (
        Pledge.objects.filter(**{member_field: cm})
        .annotate(
            paid_total=Coalesce(
                Subquery(payment_total_sq, output_field=DecimalField(max_digits=12, decimal_places=2)),
                Value(0),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )
        .annotate(
            remaining=ExpressionWrapper(
                F(amount_field) - F("paid_total"),
                output_field=DecimalField(max_digits=12, decimal_places=2),
            )
        )
    )

    if date_field:
        qs = qs.order_by(F(date_field).desc(nulls_last=True), "-id")
    else:
        qs = qs.order_by("-id")

    return render(request, "member_pledge_list.html", {"pledges": qs})


@login_required
def member_pledge_create(request):
    """
    ✅ Member anatengeneza pledge mpya (lakini hawezi kujipunguzia).
    """
    cm = getattr(request.user, "church_member", None)
    if not cm:
        messages.error(request, "Account hii haijaunganishwa na Church Member. Wasiliana na Admin.")
        return redirect("member_dashboard")

    member_field = _pick_field(Pledge, ["member", "church_member"])
    amount_field = _pick_field(Pledge, ["pledge_amount", "amount"])
    construction_field = _pick_field(Pledge, ["construction_amount", "pledge_for_construction"])
    envelope_field = _pick_field(Pledge, ["envelope_number", "envelope"])
    living_field = _pick_field(Pledge, ["living_place", "current_living_place", "residence"])
    phone_field = _pick_field(Pledge, ["phone_number", "phone"])
    year_field = _pick_field(Pledge, ["year"])
    month_field = _pick_field(Pledge, ["month"])
    date_field = _pick_field(Pledge, ["date_given", "date"])
    created_by_field = _pick_field(Pledge, ["created_by", "user"])

    if not member_field or not amount_field:
        messages.error(request, "Pledge model haina fields sahihi (member/amount).")
        return redirect("member_dashboard")

    if request.method == "POST":
        envelope = (request.POST.get("envelope_number") or "").strip()
        living_place = (request.POST.get("living_place") or "").strip()
        phone = (request.POST.get("phone_number") or "").strip()

        pledge_amount_raw = request.POST.get("pledge_amount") or request.POST.get("amount") or "0"
        construction_raw = request.POST.get("construction_amount") or "0"
        year_val = request.POST.get("year")
        month_val = request.POST.get("month")
        date_given_raw = request.POST.get("date_given")

        try:
            pledge_amount = Decimal(str(pledge_amount_raw))
        except Exception:
            pledge_amount = Decimal("0")

        try:
            construction_amount = Decimal(str(construction_raw))
        except Exception:
            construction_amount = Decimal("0")

        date_given = _parse_any_date(date_given_raw)

        create_kwargs = {
            member_field: cm,       # ✅ link pledge to this member
            amount_field: pledge_amount,
        }

        if construction_field:
            create_kwargs[construction_field] = construction_amount
        if envelope_field:
            create_kwargs[envelope_field] = envelope
        if living_field:
            create_kwargs[living_field] = living_place
        if phone_field:
            create_kwargs[phone_field] = phone
        if year_field and year_val:
            create_kwargs[year_field] = year_val
        if month_field and month_val:
            create_kwargs[month_field] = month_val
        if date_field and date_given:
            create_kwargs[date_field] = date_given
        if created_by_field:
            create_kwargs[created_by_field] = request.user

        Pledge.objects.create(**create_kwargs)

        messages.success(request, "✅ Pledge yako imesajiliwa kikamilifu.")
        return redirect("member_pledges")

    return render(request, "member_pledge_form.html")


@login_required
def member_pledge_detail(request, pk: int):
    """
    ✅ Member anaona pledge moja + history ya payments (zilizorekodiwa na accountant/chair).
    """
    cm = getattr(request.user, "church_member", None)
    if not cm:
        messages.error(request, "Account hii haijaunganishwa na Church Member. Wasiliana na Admin.")
        return redirect("member_dashboard")

    member_field = _pick_field(Pledge, ["member", "church_member"])
    amount_field = _pick_field(Pledge, ["pledge_amount", "amount"])

    if not member_field or not amount_field:
        messages.error(request, "Pledge model haina fields sahihi (member/amount).")
        return redirect("member_dashboard")

    pledge = get_object_or_404(Pledge, pk=pk, **{member_field: cm})

    payments = PledgePayment.objects.filter(pledge=pledge).order_by("-paid_on", "-id")

    paid_total = payments.aggregate(
        total=Coalesce(Sum("amount"), Value(0), output_field=DecimalField(max_digits=12, decimal_places=2))
    )["total"] or Decimal("0")

    pledge_amount = getattr(pledge, amount_field) or Decimal("0")
    remaining = pledge_amount - paid_total

    return render(
        request,
        "member_pledge_detail.html",
        {"pledge": pledge, "payments": payments, "paid_total": paid_total, "remaining": remaining},
    )
