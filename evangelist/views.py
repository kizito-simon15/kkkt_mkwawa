# evangelist/views.py
from __future__ import annotations

from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import ListView

from members.forms import ChurchMemberForm
from members.models import ChurchMember
from leaders.models import Leader
from settings.models import Cell, OutStation
from notifications.models import Notification
from news.forms import NewsForm
from news.models import News, NewsMedia
from finance.models import OfferingCategory
from sms.models import SentSMS, IncomingSMS
from sms.utils import send_sms

from members.utils import get_membership_distribution_analysis
from leaders.utils import get_leaders_distribution_trend
from .forms import EvangelistReportForm, ElderDutyFormSet


# -------------------------------------------------------------------
# Helpers (DRY)
# -------------------------------------------------------------------
def _role(user) -> str:
    return (getattr(user, "user_type", "") or "").strip().upper().replace(" ", "_")


def _get_cm(user):
    """
    Jaribu kupata ChurchMember kwa relation tofauti.
    """
    for attr in ("church_member", "member", "churchmember", "church_member_user"):
        cm = getattr(user, attr, None)
        if cm:
            return cm
    return None


def _require_evangelist(request):
    """
    Ruhusu Evangelist kwa njia mbili:

    A) user_type == 'EVANGELIST'
       - Hatumlazimishi kuwa na leader, lakini tukipata church_member tutairudisha.

    B) user_type == 'CHURCH_MEMBER'/'MEMBER' + ana Leader occupation yenye "Evangelist"
       - Hapa tunalazimisha awe linked na active + leader.
    """
    user = request.user
    role = _role(user)

    if user.is_superuser:
        return user, None, None

    if role == "EVANGELIST":
        cm = _get_cm(user)
        leader = None
        if cm:
            leader = getattr(cm, "leader", None) or Leader.objects.filter(church_member=cm).first()
        return user, cm, leader

    if role not in {"CHURCH_MEMBER", "MEMBER"}:
        raise PermissionDenied("Access denied: Only Evangelists can access this area.")

    cm = _get_cm(user)
    if not cm:
        raise PermissionDenied("Access denied: This account is not linked to a ChurchMember.")

    status = (getattr(cm, "status", "") or "").strip().lower()
    if status != "active":
        raise PermissionDenied("Access denied: ChurchMember must be active.")

    leader = getattr(cm, "leader", None) or Leader.objects.filter(church_member=cm).first()
    if not leader:
        raise PermissionDenied("Access denied: ChurchMember is not a Leader.")

    occ = (getattr(leader, "occupation", "") or "").strip().lower()
    if "evangelist" not in occ:
        raise PermissionDenied("Access denied: Only Evangelists can access this area.")

    return user, cm, leader


def _s(v, fallback="----"):
    return v if v not in (None, "") else fallback


def _fmt_bool(v):
    return "✅" if bool(v) else "❌"


def _calculate_age(dob):
    if not dob:
        return "----"
    today = date.today()
    years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return f"{years} years old"


def _since_created(dt):
    if not dt:
        return "N/A"
    delta = timezone.now() - dt
    if delta.days < 1:
        if delta.seconds < 60:
            return "Just now"
        if delta.seconds < 3600:
            return f"{delta.seconds // 60} minute(s) ago"
        return f"{delta.seconds // 3600} hour(s) ago"
    if delta.days == 1:
        return "1 day ago"
    if delta.days < 7:
        return f"{delta.days} day(s) ago"
    if delta.days < 30:
        return f"{delta.days // 7} week(s) ago"
    if delta.days < 365:
        return f"{delta.days // 30} month(s) ago"
    return f"{delta.days // 365} year(s) ago"


def _time_since(created_at):
    if not created_at:
        return "N/A"
    delta = timezone.now() - created_at
    if delta < timedelta(minutes=1):
        return "Just now"
    if delta < timedelta(hours=1):
        m = delta.seconds // 60
        return f"{m} minute{'s' if m > 1 else ''} ago"
    if delta < timedelta(days=1):
        h = delta.seconds // 3600
        return f"{h} hour{'s' if h > 1 else ''} ago"
    if delta < timedelta(weeks=1):
        d = delta.days
        return f"{d} day{'s' if d > 1 else ''} ago"
    if delta < timedelta(days=30):
        w = delta.days // 7
        return f"{w} week{'s' if w > 1 else ''} ago"
    if delta < timedelta(days=365):
        mo = delta.days // 30
        return f"{mo} month{'s' if mo > 1 else ''} ago"
    y = delta.days // 365
    return f"{y} year{'s' if y > 1 else ''} ago"


def _calc_time_in_service(start_date):
    if not start_date:
        return "----"
    today = date.today()
    years = today.year - start_date.year
    months = today.month - start_date.month
    days = today.day - start_date.day
    if days < 0:
        months -= 1
        days += 30
    if months < 0:
        years -= 1
        months += 12
    return f"{years} years, {months} months, {days} days"


def _get_evangelist_street(request):
    user, church_member, leader = _require_evangelist(request)
    if not church_member:
        return ""
    return (getattr(church_member, "address", "") or "").strip()


def _get_evangelist_members_queryset(request):
    street = _get_evangelist_street(request)
    if not street:
        return ChurchMember.objects.none()
    return ChurchMember.objects.filter(address__iexact=street).order_by("full_name")


# -------------------------------------------------------------------
# 1) Evangelist Profile / Details
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_details(request):
    user, church_member, leader = _require_evangelist(request)

    outstation_name = "Not Assigned"
    cell_name = "Not Assigned"
    if church_member and getattr(church_member, "cell", None):
        cell_name = church_member.cell.name
        if getattr(church_member.cell, "outstation", None):
            outstation_name = church_member.cell.outstation.name

    account_details = {
        "Username": _s(getattr(user, "username", None), "Not provided"),
        "Email": _s(getattr(user, "email", None), "Not provided"),
        "Phone Number": _s(getattr(user, "phone_number", None), "Not provided"),
        "User Type": _s(getattr(user, "user_type", None), "Not provided"),
        "Date Created": user.date_joined.strftime("%d %B %Y") if getattr(user, "date_joined", None) else "----",
    }

    if not church_member:
        membership_details = {
            "Info": "This Evangelist account is not linked to a Church Member profile. Contact admin to link it.",
            "Outstation": outstation_name,
            "Cell": cell_name,
        }
        leadership_details = {
            "Occupation": "EVANGELIST",
            "Start Date": "----",
            "Responsibilities": "----",
            "Time in Service": "----",
            "Outstation Assignment": "----",
        }
        certificates = {"Baptism Certificate": None, "Confirmation Certificate": None}
        passport_url = None
    else:
        membership_details = {
            "Full Name": _s(getattr(church_member, "full_name", None), "Not provided"),
            "Member ID": _s(getattr(church_member, "member_id", None), "Not provided"),
            "Date of Birth": church_member.date_of_birth.strftime("%d %B %Y")
            if getattr(church_member, "date_of_birth", None)
            else "Not Available",
            "Age": _calculate_age(getattr(church_member, "date_of_birth", None)),
            "Gender": _s(getattr(church_member, "gender", None), "Not provided"),
            "Phone Number": _s(getattr(church_member, "phone_number", None), "Not provided"),
            "Email": _s(getattr(church_member, "email", None), "Not provided"),
            "Address": _s(getattr(church_member, "address", None), "Not provided"),
            "Outstation": outstation_name,
            "Cell": cell_name,
            "Baptized": _fmt_bool(getattr(church_member, "is_baptised", False)),
            "Date of Baptism": church_member.date_of_baptism.strftime("%d %B %Y")
            if getattr(church_member, "date_of_baptism", None)
            else "Not Available",
            "Confirmed": _fmt_bool(getattr(church_member, "is_confirmed", False)),
            "Date Confirmed": church_member.date_confirmed.strftime("%d %B %Y")
            if getattr(church_member, "date_confirmed", None)
            else "Not Available",
            "Marital Status": _s(getattr(church_member, "marital_status", None), "Not Available"),
            "Date of Marriage": church_member.date_of_marriage.strftime("%d %B %Y")
            if getattr(church_member, "date_of_marriage", None)
            else "Not Available",
            "Emergency Contact Name": _s(getattr(church_member, "emergency_contact_name", None), "Not provided"),
            "Emergency Contact Phone": _s(getattr(church_member, "emergency_contact_phone", None), "Not provided"),
        }

        leadership_details = {
            "Occupation": _s(getattr(leader, "occupation", None), "Not provided") if leader else "Not Assigned",
            "Start Date": leader.start_date.strftime("%d %B %Y") if (leader and getattr(leader, "start_date", None)) else "Not Available",
            "Responsibilities": _s(getattr(leader, "responsibilities", None), "Not Provided") if leader else "----",
            "Time in Service": _s(getattr(leader, "time_in_service", None), "Not Provided") if leader else "----",
            "Outstation Assignment": leader.outstation.name if (leader and getattr(leader, "outstation", None)) else "Not Assigned",
        }

        certificates = {
            "Baptism Certificate": church_member.baptism_certificate.url if getattr(church_member, "baptism_certificate", None) else None,
            "Confirmation Certificate": church_member.confirmation_certificate.url if getattr(church_member, "confirmation_certificate", None) else None,
        }
        passport_url = church_member.passport.url if getattr(church_member, "passport", None) else None

    return render(
        request,
        "evangelist/evangelist_details.html",
        {
            "passport_url": passport_url,
            "account_details": account_details,
            "membership_details": membership_details,
            "leadership_details": leadership_details,
            "certificates": certificates,
        },
    )


# -------------------------------------------------------------------
# 2) Members Home + Lists + Detail + Create
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_members_home(request):
    user, my_church_member, my_leader = _require_evangelist(request)

    if not my_church_member or not my_church_member.address:
        member_qs = ChurchMember.objects.none()
    else:
        member_qs = ChurchMember.objects.filter(address__iexact=my_church_member.address)

    total_active_members = member_qs.filter(status="Active").count()
    total_inactive_members = member_qs.filter(status="Inactive").count()
    membership_distribution_data = get_membership_distribution_analysis()

    return render(
        request,
        "evangelist/members/members_home.html",
        {
            "total_active_members": total_active_members,
            "total_inactive_members": total_inactive_members,
            "membership_distribution_data": membership_distribution_data,
        },
    )


@login_required(login_url="login")
def evangelist_create_church_member(request):
    user, my_church_member, my_leader = _require_evangelist(request)

    if not my_church_member:
        messages.error(
            request,
            "❌ Evangelist account hii haijaunganishwa na Church Member profile. Wasiliana na admin."
        )
        return redirect("evangelist_church_member_list")

    if not my_church_member.address:
        messages.error(
            request,
            "❌ Evangelist huyu hana mtaa uliopangwa bado. Wasiliana na admin."
        )
        return redirect("evangelist_church_member_list")

    if request.method == "POST":
        form = ChurchMemberForm(request.POST, request.FILES)
        if "cell" in form.fields:
            form.fields.pop("cell")

        if form.is_valid():
            try:
                member = form.save(commit=False)
                member.address = my_church_member.address
                member.cell = None
                member.save()
                form.save_m2m()

                messages.success(
                    request,
                    f"✅ Msharika {member.full_name} ameongezwa kwa mafanikio kwenye mtaa wako."
                )
                return redirect("evangelist_church_member_list")

            except ValidationError as e:
                for msg in e.messages:
                    messages.error(request, f"❌ {msg}")
        else:
            messages.error(
                request,
                "❌ Imeshindwa kuhifadhi msharika. Tafadhali sahihisha makosa yaliyo hapa chini."
            )
    else:
        form = ChurchMemberForm()
        if "cell" in form.fields:
            form.fields.pop("cell")

    return render(
        request,
        "members/church_member_form.html",
        {
            "form": form,
            "is_update": False,
            "base_template": "evangelist_base.html",
            "form_title": "➕ Register Member",
            "cancel_url": "evangelist_church_member_list",
        },
    )


@login_required(login_url="login")
def evangelist_church_member_list(request):
    user, church_member, leader = _require_evangelist(request)

    name_query = request.GET.get("name", "").strip()
    gender_query = request.GET.get("gender", "").strip()
    outstation_query = request.GET.get("outstation", "").strip()

    qs = (
        ChurchMember.objects.select_related("cell__outstation")
        .filter(status="Active")
        .order_by("full_name")
    )

    if church_member and church_member.address:
        qs = qs.filter(address__iexact=church_member.address)
    else:
        qs = ChurchMember.objects.none()

    if name_query:
        qs = qs.filter(
            Q(full_name__icontains=name_query) |
            Q(member_id__icontains=name_query)
        )

    if gender_query:
        qs = qs.filter(gender=gender_query)

    if outstation_query:
        qs = qs.filter(cell__outstation_id=outstation_query)

    for m in qs:
        m.time_since_created = _since_created(getattr(m, "date_created", None))

    context = {
        "church_members": qs,
        "total_members": qs.count(),
        "total_males": qs.filter(gender="Male").count(),
        "total_females": qs.filter(gender="Female").count(),
        "cells": [],
        "outstations": [],
        "name_query": name_query,
        "gender_query": gender_query,
        "cell_query": "",
        "outstation_query": outstation_query,
        "can_add_member": True,
    }

    return render(request, "evangelist/members/church_member_list.html", context)


@login_required(login_url="login")
def evangelist_inactive_church_member_list(request):
    user, church_member, leader = _require_evangelist(request)

    name_query = request.GET.get("name", "").strip()
    gender_query = request.GET.get("gender", "").strip()
    outstation_query = request.GET.get("outstation", "").strip()

    qs = (
        ChurchMember.objects.select_related("cell__outstation")
        .filter(status="Inactive")
        .order_by("full_name")
    )

    if church_member and church_member.address:
        qs = qs.filter(address__iexact=church_member.address)
    else:
        qs = ChurchMember.objects.none()

    if name_query:
        qs = qs.filter(Q(full_name__icontains=name_query) | Q(member_id__icontains=name_query))
    if gender_query:
        qs = qs.filter(gender=gender_query)
    if outstation_query:
        qs = qs.filter(cell__outstation_id=outstation_query)

    for m in qs:
        m.time_since_created = _since_created(getattr(m, "date_created", None))

    context = {
        "church_members": qs,
        "total_members": qs.count(),
        "total_males": qs.filter(gender="Male").count(),
        "total_females": qs.filter(gender="Female").count(),
        "cells": [],
        "outstations": [],
        "name_query": name_query,
        "gender_query": gender_query,
        "cell_query": "",
        "outstation_query": outstation_query,
        "can_add_member": False,
    }
    return render(request, "evangelist/members/church_member_list.html", context)


@login_required(login_url="login")
def evangelist_church_member_detail(request, pk):
    user, my_church_member, leader = _require_evangelist(request)

    if not my_church_member or not my_church_member.address:
        raise PermissionDenied("Access denied: Evangelist has no assigned street.")

    church_member = get_object_or_404(
        ChurchMember.objects.select_related("cell__outstation"),
        pk=pk,
        address__iexact=my_church_member.address,
    )

    since_created = _since_created(getattr(church_member, "date_created", None))

    cell_name = church_member.cell.name if getattr(church_member, "cell", None) else "----"
    outstation_name = (
        church_member.cell.outstation.name
        if getattr(church_member, "cell", None) and getattr(church_member.cell, "outstation", None)
        else "----"
    )

    documents = {
        "📜 Baptism Certificate": church_member.baptism_certificate.url if getattr(church_member, "baptism_certificate", None) else None,
        "🕊️ Confirmation Certificate": church_member.confirmation_certificate.url if getattr(church_member, "confirmation_certificate", None) else None,
        "📸 Passport": church_member.passport.url if getattr(church_member, "passport", None) else None,
    }

    details = {
        "👤 Full Name": _s(getattr(church_member, "full_name", None)),
        "🆔 Member ID": _s(getattr(church_member, "member_id", None)),
        "🎂 Date of Birth": church_member.date_of_birth.strftime("%d %B, %Y") if getattr(church_member, "date_of_birth", None) else "----",
        "🔢 Age": _calculate_age(getattr(church_member, "date_of_birth", None)),
        "⚥ Gender": _s(getattr(church_member, "gender", None)),
        "📞 Phone Number": _s(getattr(church_member, "phone_number", None)),
        "📧 Email": _s(getattr(church_member, "email", None)),
        "🏠 Address": _s(getattr(church_member, "address", None)),
        "📍 Outstation": outstation_name,
        "🏘️ Cell": cell_name,
        "🔘 Status": "✅ Active" if getattr(church_member, "status", "") == "Active" else "❌ Inactive",
        "📅 Date Created": (
            f"{timezone.localtime(church_member.date_created).strftime('%d %B, %Y %I:%M %p')} ({since_created})"
            if getattr(church_member, "date_created", None)
            else "----"
        ),
        "🌊 Baptized": _fmt_bool(getattr(church_member, "is_baptised", False)),
        "🗓️ Date of Baptism": church_member.date_of_baptism.strftime("%d %B, %Y") if getattr(church_member, "date_of_baptism", None) else "----",
        "🕊️ Confirmed": _fmt_bool(getattr(church_member, "is_confirmed", False)),
        "🗓️ Date of Confirmation": church_member.date_confirmed.strftime("%d %B, %Y") if getattr(church_member, "date_confirmed", None) else "----",
        "💍 Marital Status": _s(getattr(church_member, "marital_status", None)),
        "🗓️ Date of Marriage": church_member.date_of_marriage.strftime("%d %B, %Y") if getattr(church_member, "date_of_marriage", None) else "----",
        "📛 Emergency Contact Name": _s(getattr(church_member, "emergency_contact_name", None)),
        "📞 Emergency Contact Phone": _s(getattr(church_member, "emergency_contact_phone", None)),
    }

    return render(
        request,
        "evangelist/members/church_member_detail.html",
        {"church_member": church_member, "details": details, "documents": documents},
    )


# -------------------------------------------------------------------
# 3) Leaders Home + Lists + Detail
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_leaders_home(request):
    user, my_church_member, my_leader = _require_evangelist(request)

    if not my_church_member or not my_church_member.address:
        leader_qs = Leader.objects.none()
    else:
        leader_qs = Leader.objects.filter(church_member__address__iexact=my_church_member.address)

    total_active_leaders = leader_qs.filter(church_member__status="Active").count()
    total_inactive_leaders = leader_qs.filter(church_member__status="Inactive").count()
    leaders_distribution_data = get_leaders_distribution_trend()

    return render(
        request,
        "evangelist/leaders/leaders_home.html",
        {
            "total_active_leaders": total_active_leaders,
            "total_inactive_leaders": total_inactive_leaders,
            "leaders_distribution_data": leaders_distribution_data,
        },
    )


@login_required(login_url="login")
def evangelist_leader_list_view(request):
    user, my_church_member, my_leader = _require_evangelist(request)

    if not my_church_member or not my_church_member.address:
        raise PermissionDenied("Access denied: Evangelist has no assigned street.")

    search_name = request.GET.get("search_name", "").strip()
    search_gender = request.GET.get("search_gender", "")
    search_occupation = request.GET.get("search_occupation", "")
    search_outstation = request.GET.get("search_outstation", "")

    leaders = (
        Leader.objects.select_related("church_member__cell__outstation", "outstation")
        .filter(
            church_member__status="Active",
            church_member__address__iexact=my_church_member.address,
        )
        .order_by("church_member__full_name")
    )

    if search_name:
        leaders = leaders.filter(
            Q(church_member__full_name__icontains=search_name)
            | Q(church_member__member_id__icontains=search_name)
        )
    if search_gender:
        leaders = leaders.filter(church_member__gender=search_gender)
    if search_occupation:
        leaders = leaders.filter(occupation=search_occupation)
    if search_outstation:
        leaders = leaders.filter(church_member__cell__outstation_id=search_outstation)

    for l in leaders:
        l.time_in_service_display = _calc_time_in_service(getattr(l, "start_date", None))

    all_occupations = [c[0] for c in Leader.OCCUPATION_CHOICES]

    return render(
        request,
        "evangelist/leaders/leader_list.html",
        {
            "leaders": leaders,
            "total_leaders": leaders.count(),
            "total_male": leaders.filter(church_member__gender="Male").count(),
            "total_female": leaders.filter(church_member__gender="Female").count(),
            "all_cells": [],
            "all_outstations": [],
            "all_occupations": all_occupations,
            "search_name": search_name,
            "search_gender": search_gender,
            "search_occupation": search_occupation,
            "search_cell": "",
            "search_outstation": search_outstation,
            "can_add_leader": False,
        },
    )


@login_required(login_url="login")
def evangelist_inactive_leader_list_view(request):
    user, my_church_member, my_leader = _require_evangelist(request)

    if not my_church_member or not my_church_member.address:
        raise PermissionDenied("Access denied: Evangelist has no assigned street.")

    search_name = request.GET.get("search_name", "").strip()
    search_gender = request.GET.get("search_gender", "")
    search_occupation = request.GET.get("search_occupation", "")
    search_outstation = request.GET.get("search_outstation", "")

    leaders = (
        Leader.objects.select_related("church_member__cell__outstation", "outstation")
        .filter(
            church_member__status="Inactive",
            church_member__address__iexact=my_church_member.address,
        )
        .order_by("church_member__full_name")
    )

    if search_name:
        leaders = leaders.filter(
            Q(church_member__full_name__icontains=search_name)
            | Q(church_member__member_id__icontains=search_name)
        )
    if search_gender:
        leaders = leaders.filter(church_member__gender=search_gender)
    if search_occupation:
        leaders = leaders.filter(occupation=search_occupation)
    if search_outstation:
        leaders = leaders.filter(church_member__cell__outstation_id=search_outstation)

    for l in leaders:
        l.time_in_service_display = _calc_time_in_service(getattr(l, "start_date", None))

    all_occupations = [c[0] for c in Leader.OCCUPATION_CHOICES]

    return render(
        request,
        "evangelist/leaders/inactive_leader_list.html",
        {
            "leaders": leaders,
            "total_leaders": leaders.count(),
            "total_male": leaders.filter(church_member__gender="Male").count(),
            "total_female": leaders.filter(church_member__gender="Female").count(),
            "all_cells": [],
            "all_outstations": [],
            "all_occupations": all_occupations,
            "search_name": search_name,
            "search_gender": search_gender,
            "search_occupation": search_occupation,
            "search_cell": "",
            "search_outstation": search_outstation,
            "can_add_leader": False,
        },
    )


@login_required(login_url="login")
def evangelist_leader_detail_view(request, pk):
    user, my_church_member, my_leader = _require_evangelist(request)

    if not my_church_member or not my_church_member.address:
        raise PermissionDenied("Access denied: Evangelist has no assigned street.")

    leader = get_object_or_404(
        Leader.objects.select_related("church_member__cell__outstation", "outstation"),
        pk=pk,
        church_member__address__iexact=my_church_member.address,
    )
    church_member = leader.church_member

    since_created = _since_created(getattr(leader, "date_created", None))
    outstation_name = (
        leader.outstation.name
        if getattr(leader, "outstation", None)
        else (
            church_member.cell.outstation.name
            if getattr(church_member, "cell", None) and getattr(church_member.cell, "outstation", None)
            else "Not Assigned"
        )
    )
    cell_name = church_member.cell.name if getattr(church_member, "cell", None) else "Not Assigned"

    leader_details = [
        ("📛 Full Name", _s(getattr(church_member, "full_name", None))),
        ("🆔 Leader ID", _s(getattr(leader, "leader_id", None))),
        ("🆔 Member ID", _s(getattr(church_member, "member_id", None))),
        ("🎂 Date of Birth", church_member.date_of_birth.strftime("%d %B, %Y") if getattr(church_member, "date_of_birth", None) else "----"),
        ("🔢 Age", _calculate_age(getattr(church_member, "date_of_birth", None))),
        ("⚥ Gender", _s(getattr(church_member, "gender", None))),
        ("📞 Phone Number", _s(getattr(church_member, "phone_number", None))),
        ("📧 Email", _s(getattr(church_member, "email", None))),
        ("🏠 Address", _s(getattr(church_member, "address", None))),
        ("📍 Outstation", outstation_name),
        ("🏘️ Cell", cell_name),
        ("📅 Date Created", f"{timezone.localtime(leader.date_created).strftime('%d %B, %Y %I:%M %p')} ({since_created})" if getattr(leader, "date_created", None) else "----"),
        ("📅 Start Date", leader.start_date.strftime("%d %B, %Y") if getattr(leader, "start_date", None) else "----"),
        ("⏳ Time in Service", _calc_time_in_service(getattr(leader, "start_date", None))),
        ("📋 Responsibilities", _s(getattr(leader, "responsibilities", None))),
        ("💍 Marital Status", _s(getattr(church_member, "marital_status", None))),
        ("📅 Date of Marriage", church_member.date_of_marriage.strftime("%d %B, %Y") if getattr(church_member, "date_of_marriage", None) else "----"),
        ("🕊️ Baptized", _fmt_bool(getattr(church_member, "is_baptised", False))),
        ("📅 Date of Baptism", church_member.date_of_baptism.strftime("%d %B, %Y") if getattr(church_member, "date_of_baptism", None) else "----"),
        ("✅ Confirmed", _fmt_bool(getattr(church_member, "is_confirmed", False))),
        ("📅 Date Confirmed", church_member.date_confirmed.strftime("%d %B, %Y") if getattr(church_member, "date_confirmed", None) else "----"),
        ("📛 Emergency Contact Name", _s(getattr(church_member, "emergency_contact_name", None))),
        ("📞 Emergency Contact Phone", _s(getattr(church_member, "emergency_contact_phone", None))),
    ]

    return render(
        request,
        "evangelist/leaders/leader_detail.html",
        {"leader": leader, "leader_details": leader_details},
    )


# -------------------------------------------------------------------
# 4) Evangelist SMS Center
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_sms_home(request):
    user, church_member, leader = _require_evangelist(request)

    street = (getattr(church_member, "address", "") or "").strip() if church_member else ""

    sent_count = SentSMS.objects.filter(sender_user=request.user).count()

    inbox_count = IncomingSMS.objects.filter(
        street_name__iexact=street
    ).count() if street else 0

    unread_inbox_count = IncomingSMS.objects.filter(
        street_name__iexact=street,
        is_read=False
    ).count() if street else 0

    context = {
        "street_name": street,
        "sent_count": sent_count,
        "inbox_count": inbox_count,
        "unread_inbox_count": unread_inbox_count,
    }
    return render(request, "evangelist/sms/sms_home.html", context)


@login_required(login_url="login")
def evangelist_sms_compose(request):
    user, church_member, leader = _require_evangelist(request)

    if not church_member or not church_member.address:
        messages.error(request, "❌ Evangelist hana mtaa uliopangwa.")
        return redirect("evangelist_sms_home")

    street = church_member.address.strip()
    members = ChurchMember.objects.filter(address__iexact=street).order_by("full_name")

    if request.method == "POST":
        recipient_ids = request.POST.getlist("recipients")
        message = (request.POST.get("message") or "").strip()

        if not recipient_ids:
            messages.error(request, "❌ Chagua recipient angalau mmoja.")
        elif not message:
            messages.error(request, "❌ Andika ujumbe kwanza.")
        else:
            selected_members = members.filter(id__in=recipient_ids)
            success_count = 0
            failed_count = 0
            sender_name = getattr(church_member, "full_name", "") or request.user.username

            for member in selected_members:
                result = send_sms(
                    to=member.phone_number,
                    message=message,
                    member=member,
                    reference="evangelist-sms",
                    sender_user=request.user,
                    sender_name=sender_name,
                    street_name=street,
                )
                if result.get("success"):
                    success_count += 1
                else:
                    failed_count += 1

            if success_count:
                messages.success(request, f"✅ SMS zimetumwa kwa recipients {success_count}.")
            if failed_count:
                messages.warning(request, f"⚠️ SMS {failed_count} zimeshindwa kutumwa.")

            return redirect("evangelist_sms_sent")

    context = {
        "members": members,
        "street_name": street,
    }
    return render(request, "evangelist/sms/sms_compose.html", context)


@login_required(login_url="login")
def evangelist_sms_sent(request):
    _require_evangelist(request)

    sent_messages = SentSMS.objects.filter(
        sender_user=request.user
    ).select_related("recipient").order_by("-sent_at")

    return render(
        request,
        "evangelist/sms/sms_sent.html",
        {"sent_messages": sent_messages},
    )


@login_required(login_url="login")
def evangelist_sms_inbox(request):
    user, church_member, leader = _require_evangelist(request)

    street = (getattr(church_member, "address", "") or "").strip() if church_member else ""
    inbox_messages = IncomingSMS.objects.none()

    if street:
        inbox_messages = IncomingSMS.objects.filter(
            street_name__iexact=street
        ).select_related("member").order_by("-received_at")

        inbox_messages.filter(is_read=False).update(is_read=True)

    return render(
        request,
        "evangelist/sms/sms_inbox.html",
        {
            "inbox_messages": inbox_messages,
            "street_name": street,
        },
    )


# -------------------------------------------------------------------
# 5) Evangelist Chatbot + Notifications
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_chatbot_view(request):
    _require_evangelist(request)

    faq = {
        "How can I see my details?": "Open your dashboard then click Details.",
        "How can I see the posts?": "Go to Posts from your dashboard or sidebar.",
        "How can I see the notifications?": "Open Notifications from your dashboard.",
        "How can I get more support?": "Email: kigangomkwawa123@gmail.com / Call: +255767972343",
    }

    return render(request, "evangelist/churchmember/chatbot.html", {"faq": faq})


@login_required(login_url="login")
def evangelist_notifications_view(request):
    user, church_member, leader = _require_evangelist(request)

    if not church_member:
        messages.info(request, "This Evangelist account has no linked ChurchMember profile, so there are no personal notifications.")
        notifications = Notification.objects.none()
    else:
        notifications = Notification.objects.filter(church_member=church_member).order_by("-created_at")
        notifications.filter(is_read=False).update(is_read=True)

    return render(
        request,
        "evangelist/churchmember/member_notifications.html",
        {"notifications": notifications},
    )


# -------------------------------------------------------------------
# 6) Evangelist News (create/list/detail/delete/home)
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_news_home(request):
    _require_evangelist(request)
    return render(request, "evangelist/news/news_home.html", {"news_count": News.objects.count()})


@login_required(login_url="login")
def evangelist_news_list_view(request):
    _require_evangelist(request)

    news_list = News.objects.all().order_by("-created_at")
    for n in news_list:
        n.time_since_created = _time_since(getattr(n, "created_at", None))

    return render(request, "evangelist/news/news_list.html", {"news_list": news_list})


@login_required(login_url="login")
def evangelist_news_detail_view(request, pk):
    _require_evangelist(request)

    news = get_object_or_404(News, pk=pk)
    news.time_since_created = _time_since(getattr(news, "created_at", None))

    images = news.media.filter(media_type="image")
    videos = news.media.filter(media_type="video")
    documents = news.media.filter(media_type="document")

    return render(
        request,
        "evangelist/news/news_detail.html",
        {"news": news, "images": images, "videos": videos, "documents": documents},
    )


@login_required(login_url="login")
def evangelist_create_news_view(request, pk=None):
    _require_evangelist(request)

    news = get_object_or_404(News, pk=pk) if pk else None

    if request.method == "POST":
        form = NewsForm(request.POST, instance=news)
        media_types = request.POST.getlist("media_type")
        media_files = request.FILES.getlist("file")

        if form.is_valid():
            saved_news = form.save()

            if pk:
                saved_news.media.all().delete()

            for media_type, media_file in zip(media_types, media_files):
                if media_type and media_file:
                    NewsMedia.objects.create(
                        news=saved_news, media_type=media_type, file=media_file
                    )

            messages.success(request, "✅ News saved successfully!")
            return redirect("evangelist_news_list")
        else:
            messages.error(request, "❌ Please correct the errors in the form.")
    else:
        form = NewsForm(instance=news)

    return render(request, "evangelist/news/create_news.html", {"form": form, "news": news})


@login_required(login_url="login")
def evangelist_delete_news_view(request, pk):
    _require_evangelist(request)

    news = get_object_or_404(News, pk=pk)

    if request.method == "POST":
        news.media.all().delete()
        news.delete()
        messages.success(request, "🗑️ News deleted successfully!")
        return redirect("evangelist_news_list")

    return render(request, "evangelist/news/delete_news.html", {"news": news})


# -------------------------------------------------------------------
# 7) Offering Categories (ListView)
# -------------------------------------------------------------------
class EvangelistOfferingCategoryListView(LoginRequiredMixin, ListView):
    model = OfferingCategory
    template_name = "evangelist/evangelist_offering_category_list.html"
    context_object_name = "categories"
    paginate_by = None

    def dispatch(self, request, *args, **kwargs):
        _require_evangelist(request)
        return super().dispatch(request, *args, **kwargs)


# -------------------------------------------------------------------
# 8) Reports
# -------------------------------------------------------------------
@login_required(login_url="login")
def evangelist_report_create(request):
    _require_evangelist(request)

    if request.method == "POST":
        report_form = EvangelistReportForm(request.POST)
        formset = ElderDutyFormSet(request.POST)

        if report_form.is_valid() and formset.is_valid():
            report = report_form.save()
            formset.instance = report
            formset.save()
            return redirect(reverse("evangelist_report_detail", args=[report.pk]))
    else:
        report_form = EvangelistReportForm()
        formset = ElderDutyFormSet()

    return render(
        request,
        "evangelist/evangelist_report_form.html",
        {"report_form": report_form, "formset": formset},
    )
