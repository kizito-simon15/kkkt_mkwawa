# finance/chair_views.py

from datetime import date
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.utils.timezone import localtime, now

from leaders.models import Leader
from members.models import ChurchMember
from settings.models import Cell, OutStation


# -------------------------------------------------
# Helpers
# -------------------------------------------------
def _role(user) -> str:
    return (getattr(user, "user_type", "") or "").strip().upper().replace(" ", "_")


def is_finance_chair(user) -> bool:
    """
    Ruhusu Finance Chair:
    - user_type == FINANCE_CHAIR
    - au CHURCH_MEMBER/MEMBER ambaye ana Leader occupation Finance Chairperson/Finance Chair
    """
    if not user.is_authenticated:
        return False

    r = _role(user)
    if r == "FINANCE_CHAIR":
        return True

    if r in {"CHURCH_MEMBER", "MEMBER"}:
        cm = getattr(user, "church_member", None)
        if not cm or getattr(cm, "status", "") != "Active":
            return False
        leader = getattr(cm, "leader", None)
        if not leader:
            return False
        occ = (getattr(leader, "occupation", "") or "").strip()
        return occ in {"Finance Chairperson", "Finance Chair"}

    return False


def finance_chair_required(view_func):
    @wraps(view_func)
    @login_required(login_url="login")
    def _wrapped(request, *args, **kwargs):
        if not is_finance_chair(request.user):
            raise PermissionDenied("Access denied: Finance Chair only.")
        return view_func(request, *args, **kwargs)

    return _wrapped


def _fmt_bool(v):
    return "✅" if bool(v) else "❌"


def _safe(v, fallback="----"):
    return fallback if v in (None, "", "None") else v


def _age(dob):
    if not dob:
        return "----"
    today = date.today()
    years = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return f"{years} years"


def _since_created(dt):
    if not dt:
        return "N/A"
    delta = now() - dt
    if delta.days < 1:
        if delta.seconds < 60:
            return "Just now"
        if delta.seconds < 3600:
            return f"{delta.seconds // 60} min ago"
        return f"{delta.seconds // 3600} hrs ago"
    if delta.days < 7:
        return f"{delta.days} days ago"
    if delta.days < 30:
        return f"{delta.days // 7} weeks ago"
    if delta.days < 365:
        return f"{delta.days // 30} months ago"
    return f"{delta.days // 365} years ago"


# -------------------------------------------------
# Finance Chair: Details
# -------------------------------------------------
@finance_chair_required
def finance_chair_details(request):
    user = request.user
    cm = getattr(user, "church_member", None)
    leader = getattr(cm, "leader", None) if cm else None

    # picha: profile_picture kwanza, ukikosa passport ya member
    passport_url = None
    if getattr(user, "profile_picture", None):
        try:
            passport_url = user.profile_picture.url
        except Exception:
            passport_url = None
    elif cm and getattr(cm, "passport", None):
        try:
            passport_url = cm.passport.url
        except Exception:
            passport_url = None

    outstation = "----"
    cell = "----"
    if cm and getattr(cm, "cell", None):
        cell = _safe(getattr(cm.cell, "name", None))
        if getattr(cm.cell, "outstation", None):
            outstation = _safe(getattr(cm.cell.outstation, "name", None))

    details = {
        "👤 Full Name": _safe(getattr(cm, "full_name", None) or getattr(user, "username", None)),
        "🆔 Member ID": _safe(getattr(cm, "member_id", None)),
        "🧩 User Type": _safe(_role(user)),
        "👑 Leader Occupation": _safe(getattr(leader, "occupation", None)),
        "📞 Phone": _safe(getattr(user, "phone_number", None) or getattr(cm, "phone_number", None)),
        "📧 Email": _safe(getattr(user, "email", None) or getattr(cm, "email", None)),
        "⚥ Gender": _safe(getattr(cm, "gender", None)),
        "🏠 Address": _safe(getattr(cm, "address", None)),
        "📍 Outstation": _safe(outstation),
        "🏘️ Cell": _safe(cell),
        "✅ Status": _safe(getattr(cm, "status", None)),
        "📅 Account Created": _safe(
            localtime(user.date_joined).strftime("%d %B, %Y %I:%M %p")
            if getattr(user, "date_joined", None)
            else None
        ),
    }

    # ✅ FIX: ongeza user_obj (template yako ilikuwa inaitafuta)
    context = {
        "user_obj": user,
        "passport_url": passport_url,
        "details": details,
        "church_member": cm,
        "leader": leader,
    }

    return render(request, "finance/finance_chair_details.html", context)


# -------------------------------------------------
# Finance Chair: Members (read-only)
# -------------------------------------------------
@finance_chair_required
def finance_chair_member_list(request):
    name_query = (request.GET.get("name") or "").strip()
    gender_query = (request.GET.get("gender") or "").strip()
    cell_query = (request.GET.get("cell") or "").strip()
    outstation_query = (request.GET.get("outstation") or "").strip()
    status_query = (request.GET.get("status") or "Active").strip()  # default Active

    qs = (
        ChurchMember.objects.select_related("cell__outstation")
        .order_by("full_name")
    )

    if status_query in {"Active", "Inactive"}:
        qs = qs.filter(status=status_query)

    if name_query:
        qs = qs.filter(Q(full_name__icontains=name_query) | Q(member_id__icontains=name_query))
    if gender_query:
        qs = qs.filter(gender=gender_query)
    if cell_query:
        qs = qs.filter(cell_id=cell_query)
    if outstation_query:
        qs = qs.filter(cell__outstation_id=outstation_query)

    for m in qs:
        m.time_since_created = _since_created(getattr(m, "date_created", None))

    context = {
        "church_members": qs,
        "cells": Cell.objects.all(),
        "outstations": OutStation.objects.all(),
        "name_query": name_query,
        "gender_query": gender_query,
        "cell_query": cell_query,
        "outstation_query": outstation_query,
        "status_query": status_query,
        "total_members": qs.count(),
        "total_males": qs.filter(gender="Male").count(),
        "total_females": qs.filter(gender="Female").count(),
    }
    return render(request, "finance/chair/members_list.html", context)


@finance_chair_required
def finance_chair_member_detail(request, pk):
    m = get_object_or_404(ChurchMember, pk=pk)

    cell_name = _safe(getattr(getattr(m, "cell", None), "name", None))
    outstation_name = "----"
    if getattr(m, "cell", None) and getattr(m.cell, "outstation", None):
        outstation_name = _safe(getattr(m.cell.outstation, "name", None))

    # documents safe (avoid AttributeError)
    baptism_cert = getattr(m, "baptism_certificate", None)
    confirmation_cert = getattr(m, "confirmation_certificate", None)
    marriage_cert = getattr(m, "marriage_certificate", None)

    documents = {
        "📜 Baptism Certificate": (baptism_cert.url if baptism_cert else None),
        "🕊️ Confirmation Certificate": (confirmation_cert.url if confirmation_cert else None),
        "💍 Marriage Certificate": (marriage_cert.url if marriage_cert else None),
    }

    details = {
        "👤 Full Name": _safe(getattr(m, "full_name", None)),
        "🆔 Member ID": _safe(getattr(m, "member_id", None)),
        "🎂 Date of Birth": (m.date_of_birth.strftime("%d %B, %Y") if getattr(m, "date_of_birth", None) else "----"),
        "🔢 Age": _age(getattr(m, "date_of_birth", None)),
        "⚥ Gender": _safe(getattr(m, "gender", None)),
        "📞 Phone": _safe(getattr(m, "phone_number", None)),
        "📧 Email": _safe(getattr(m, "email", None)),
        "🏠 Address": _safe(getattr(m, "address", None)),
        "📍 Outstation": outstation_name,
        "🏘️ Cell": cell_name,
        "🔘 Status": _safe(getattr(m, "status", None)),
        "📅 Date Created": (
            f"{localtime(m.date_created).strftime('%d %B, %Y %I:%M %p')} ({_since_created(getattr(m,'date_created',None))})"
            if getattr(m, "date_created", None) else "----"
        ),
        "🌊 Baptized": _fmt_bool(getattr(m, "is_baptised", False)),
        "🗓️ Date of Baptism": (m.date_of_baptism.strftime("%d %B, %Y") if getattr(m, "date_of_baptism", None) else "----"),
        "🕊️ Confirmed": _fmt_bool(getattr(m, "is_confirmed", False)),
        "🗓️ Date of Confirmation": (m.date_confirmed.strftime("%d %B, %Y") if getattr(m, "date_confirmed", None) else "----"),
        "💍 Marital Status": _safe(getattr(m, "marital_status", None)),
        "❤️ Spouse Name": _safe(getattr(m, "spouse_name", None)),
        "👶 Number of Children": _safe(getattr(m, "number_of_children", None)),
        "🗓️ Date of Marriage": (m.date_of_marriage.strftime("%d %B, %Y") if getattr(m, "date_of_marriage", None) else "----"),
        "📛 Emergency Contact Name": _safe(getattr(m, "emergency_contact_name", None)),
        "📞 Emergency Contact Phone": _safe(getattr(m, "emergency_contact_phone", None)),
    }

    passport_url = m.passport.url if getattr(m, "passport", None) else None

    return render(
        request,
        "finance/chair/member_detail.html",
        {
            "church_member": m,
            "passport_url": passport_url,
            "details": details,
            "documents": documents,
        },
    )


# -------------------------------------------------
# Finance Chair: Leaders (read-only)
# -------------------------------------------------
@finance_chair_required
def finance_chair_leader_list(request):
    name_query = (request.GET.get("name") or "").strip()
    gender_query = (request.GET.get("gender") or "").strip()
    occupation_query = (request.GET.get("occupation") or "").strip()
    cell_query = (request.GET.get("cell") or "").strip()
    outstation_query = (request.GET.get("outstation") or "").strip()

    qs = (
        Leader.objects.select_related("church_member__cell__outstation", "outstation")
        .order_by("church_member__full_name")
    )

    if name_query:
        qs = qs.filter(
            Q(church_member__full_name__icontains=name_query)
            | Q(church_member__member_id__icontains=name_query)
            | Q(leader_id__icontains=name_query)
        )
    if gender_query:
        qs = qs.filter(church_member__gender=gender_query)
    if occupation_query:
        qs = qs.filter(occupation=occupation_query)
    if cell_query:
        qs = qs.filter(church_member__cell_id=cell_query)
    if outstation_query:
        qs = qs.filter(church_member__cell__outstation_id=outstation_query)

    context = {
        "leaders": qs,
        "cells": Cell.objects.all(),
        "outstations": OutStation.objects.all(),
        "name_query": name_query,
        "gender_query": gender_query,
        "occupation_query": occupation_query,
        "cell_query": cell_query,
        "outstation_query": outstation_query,
        "total_leaders": qs.count(),
        "total_male": qs.filter(church_member__gender="Male").count(),
        "total_female": qs.filter(church_member__gender="Female").count(),
        "all_occupations": [c[0] for c in getattr(Leader, "OCCUPATION_CHOICES", [])],
    }
    return render(request, "finance/chair/leaders_list.html", context)


@finance_chair_required
def finance_chair_leader_detail(request, pk):
    leader = get_object_or_404(Leader, pk=pk)
    cm = leader.church_member

    cell_name = _safe(getattr(getattr(cm, "cell", None), "name", None), "Not Assigned")
    outstation_name = "Not Assigned"
    if getattr(cm, "cell", None) and getattr(cm.cell, "outstation", None):
        outstation_name = _safe(getattr(cm.cell.outstation, "name", None), "Not Assigned")

    passport_url = cm.passport.url if getattr(cm, "passport", None) else None

    leader_details = [
        ("📛 Full Name", _safe(getattr(cm, "full_name", None))),
        ("🆔 Leader ID", _safe(getattr(leader, "leader_id", None))),
        ("🆔 Member ID", _safe(getattr(cm, "member_id", None))),
        ("⚥ Gender", _safe(getattr(cm, "gender", None))),
        ("📞 Phone", _safe(getattr(cm, "phone_number", None))),
        ("📧 Email", _safe(getattr(cm, "email", None))),
        ("🏠 Address", _safe(getattr(cm, "address", None))),
        ("📍 Outstation", outstation_name),
        ("🏘️ Cell", cell_name),
        ("🎯 Occupation", _safe(getattr(leader, "occupation", None))),
        ("📅 Start Date", leader.start_date.strftime("%d %B, %Y") if getattr(leader, "start_date", None) else "----"),
        ("📋 Responsibilities", _safe(getattr(leader, "responsibilities", None))),
        ("📅 Leader Created", localtime(leader.date_created).strftime("%d %B, %Y %I:%M %p") if getattr(leader, "date_created", None) else "----"),
    ]

    return render(
        request,
        "finance/chair/leader_detail.html",
        {
            "leader": leader,
            "church_member": cm,
            "passport_url": passport_url,
            "leader_details": leader_details,
        },
    )

