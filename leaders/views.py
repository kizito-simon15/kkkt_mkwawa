# leaders/views.py

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localtime, now

from .forms import LeaderForm
from .models import Leader
from .utils import get_leaders_distribution_trend
from members.models import ChurchMember
from members.forms import ChurchMemberPassportForm
from settings.models import Cell, OutStation


# ==============================
#  ROLE HELPERS
# ==============================
def _normalized_role(user):
    """Return normalized user_type like ADMIN, PASTOR, EVANGELIST, etc."""
    return (user.user_type or "").strip().upper().replace(" ", "_")


def is_admin_or_superuser(user):
    """
    Only:
    - superuser, OR
    - user_type == 'ADMIN'
    """
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return _normalized_role(user) == "ADMIN"


def can_view_leaders(user):
    """
    Wanaoruhusiwa KUONA leaders (dashboard, lists, details):
    - Superuser
    - ADMIN
    - PASTOR
    - SECRETARY
    - EVANGELIST   ✅ (hapa ndo tunamruhusu Evangelist)
    """
    if not user.is_authenticated:
        return False
    if is_admin_or_superuser(user):
        return True
    role = _normalized_role(user)
    return role in {"PASTOR", "SECRETARY", "EVANGELIST"}


# ==============================
#  SHARED CALC HELPERS
# ==============================
def calculate_time_in_service(start_date):
    """
    Calculate time in service from start_date to today.
    Returns a string like '3 years, 2 months'.
    """
    if not start_date:
        return "----"

    today = date.today()
    years = today.year - start_date.year
    months = today.month - start_date.month

    if months < 0:
        years -= 1
        months += 12

    if years < 0:
        return "Not started yet"

    parts = []
    if years > 0:
        parts.append(f"{years} year{'s' if years > 1 else ''}")
    if months > 0:
        parts.append(f"{months} month{'s' if months > 1 else ''}")

    return ", ".join(parts) if parts else "Less than a month"


def calculate_since_created(date_created):
    """
    Calculate the time since the leader's record was created.
    Returns a human-friendly string.
    """
    current_time = now()
    delta = current_time - date_created

    if delta.days < 1:
        if delta.seconds < 60:
            return "Just now"
        elif delta.seconds < 3600:
            return f"{delta.seconds // 60} minute(s) ago"
        else:
            return f"{delta.seconds // 3600} hour(s) ago"
    elif delta.days == 1:
        return "1 day ago"
    elif delta.days < 7:
        return f"{delta.days} day(s) ago"
    elif delta.days < 30:
        weeks = delta.days // 7
        return f"{weeks} week(s) ago"
    elif delta.days < 365:
        months = delta.days // 30
        return f"{months} month(s) ago"
    else:
        years = delta.days // 365
        return f"{years} year(s) ago"


def calculate_age(date_of_birth):
    """
    Calculate the age of a Leader based on their date of birth.
    """
    if date_of_birth:
        today = date.today()
        age = today.year - date_of_birth.year - (
            (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
        )
        return f"{age} years old"
    return "----"


# ==============================
#  CREATE / UPDATE LEADER  (ADMIN ONLY)
# ==============================
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def create_or_update_leader(request, pk=None):
    """
    Create or update a leader.
    Only Admins & Superusers.
    """
    if pk:
        leader = get_object_or_404(Leader, pk=pk)
        action = "Update"
    else:
        leader = None
        action = "Create"

    if request.method == "POST":
        form = LeaderForm(request.POST, instance=leader)
        if form.is_valid():
            leader = form.save(commit=False)

            # Update time_in_service
            if leader.start_date:
                leader.time_in_service = calculate_time_in_service(leader.start_date)
            leader.save()

            messages.success(request, f"Leader {action.lower()}d successfully!")
            return redirect("leader_list")
        else:
            messages.error(
                request,
                f"Failed to {action.lower()} the leader. Please correct the errors below.",
            )
    else:
        form = LeaderForm(instance=leader)

    return render(
        request,
        "leaders/leader_form.html",
        {
            "form": form,
            "action": action,
        },
    )


# ==============================
#  ACTIVE LEADERS LIST (VIEWABLE BY EVANGELIST)
# ==============================
@login_required(login_url="login")
@user_passes_test(can_view_leaders, login_url="login")
def leader_list_view(request):
    """
    List of ACTIVE leaders + filters.
    Accessible by Admin, Superuser, Pastor, Secretary, Evangelist.
    """
    # 🔍 Filters
    search_name = request.GET.get("search_name", "").strip()
    search_gender = request.GET.get("search_gender", "")
    search_occupation = request.GET.get("search_occupation", "")
    search_cell = request.GET.get("search_cell", "")
    search_outstation = request.GET.get("search_outstation", "")

    # 📊 Base queryset
    leaders = (
        Leader.objects.filter(church_member__status="Active")
        .select_related("church_member", "church_member__cell", "church_member__cell__outstation")
        .order_by("church_member__full_name")
    )

    # ⏱️ Update time_in_service
    for leader in leaders:
        if leader.start_date:
            new_val = calculate_time_in_service(leader.start_date)
            if leader.time_in_service != new_val:
                leader.time_in_service = new_val
                leader.save(update_fields=["time_in_service"])

    # 🔎 Apply filters
    if search_name:
        leaders = leaders.filter(
            Q(church_member__full_name__icontains=search_name)
            | Q(church_member__member_id__icontains=search_name)
        )
    if search_gender:
        leaders = leaders.filter(church_member__gender=search_gender)
    if search_occupation:
        leaders = leaders.filter(occupation=search_occupation)
    if search_cell:
        leaders = leaders.filter(church_member__cell_id=search_cell)
    if search_outstation:
        leaders = leaders.filter(church_member__cell__outstation_id=search_outstation)

    # 📊 Counts
    total_leaders = leaders.count()
    total_male = leaders.filter(church_member__gender="Male").count()
    total_female = leaders.filter(church_member__gender="Female").count()

    # Filters data
    all_cells = Cell.objects.all()
    all_outstations = OutStation.objects.all()
    all_occupations = [choice[0] for choice in Leader.OCCUPATION_CHOICES]

    return render(
        request,
        "leaders/leader_list.html",
        {
            "leaders": leaders,
            "total_leaders": total_leaders,
            "total_male": total_male,
            "total_female": total_female,
            "all_cells": all_cells,
            "all_outstations": all_outstations,
            "all_occupations": all_occupations,
            "search_name": search_name,
            "search_gender": search_gender,
            "search_occupation": search_occupation,
            "search_cell": search_cell,
            "search_outstation": search_outstation,
        },
    )


# ==============================
#  INACTIVE LEADERS LIST (ADMIN ONLY)
# ==============================
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def inactive_leader_list_view(request):
    """
    List of INACTIVE leaders + filters.
    Admin & Superuser only.
    """
    search_name = request.GET.get("search_name", "").strip()
    search_gender = request.GET.get("search_gender", "")
    search_occupation = request.GET.get("search_occupation", "")
    search_cell = request.GET.get("search_cell", "")
    search_outstation = request.GET.get("search_outstation", "")

    leaders = (
        Leader.objects.filter(church_member__status="Inactive")
        .select_related("church_member", "church_member__cell", "church_member__cell__outstation")
        .order_by("church_member__full_name")
    )

    for leader in leaders:
        if leader.start_date:
            new_val = calculate_time_in_service(leader.start_date)
            if leader.time_in_service != new_val:
                leader.time_in_service = new_val
                leader.save(update_fields=["time_in_service"])

    if search_name:
        leaders = leaders.filter(
            Q(church_member__full_name__icontains=search_name)
            | Q(church_member__member_id__icontains=search_name)
        )
    if search_gender:
        leaders = leaders.filter(church_member__gender=search_gender)
    if search_occupation:
        leaders = leaders.filter(occupation=search_occupation)
    if search_cell:
        leaders = leaders.filter(church_member__cell_id=search_cell)
    if search_outstation:
        leaders = leaders.filter(church_member__cell__outstation_id=search_outstation)

    total_leaders = leaders.count()
    total_male = leaders.filter(church_member__gender="Male").count()
    total_female = leaders.filter(church_member__gender="Female").count()

    all_cells = Cell.objects.all()
    all_outstations = OutStation.objects.all()
    all_occupations = [choice[0] for choice in Leader.OCCUPATION_CHOICES]

    return render(
        request,
        "leaders/inactive_leader_list.html",
        {
            "leaders": leaders,
            "total_leaders": total_leaders,
            "total_male": total_male,
            "total_female": total_female,
            "all_cells": all_cells,
            "all_outstations": all_outstations,
            "all_occupations": all_occupations,
            "search_name": search_name,
            "search_gender": search_gender,
            "search_occupation": search_occupation,
            "search_cell": search_cell,
            "search_outstation": search_outstation,
        },
    )


# ==============================
#  UPDATE LEADER PASSPORT (ADMIN ONLY)
# ==============================
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def update_leader_profile(request, pk):
    """
    Update leader's profile picture (passport).
    Admin & Superuser only.
    """
    leader = get_object_or_404(Leader, pk=pk)
    church_member = leader.church_member

    if request.method == "POST":
        form = ChurchMemberPassportForm(
            request.POST, request.FILES, instance=church_member
        )
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f"✅ Profile picture updated successfully for {church_member.full_name}!",
            )
            return redirect("leader_list")
        else:
            messages.error(
                request,
                "❌ Failed to update profile picture. Please correct the errors below.",
            )
    else:
        form = ChurchMemberPassportForm(instance=church_member)

    return render(
        request,
        "members/upload_passport.html",
        {
            "form": form,
            "church_member": church_member,
        },
    )


# ==============================
#  DELETE LEADER (ADMIN ONLY)
# ==============================
@login_required(login_url="login")
@user_passes_test(is_admin_or_superuser, login_url="login")
def delete_leader(request, pk):
    """
    Delete a leader.
    Admin & Superuser only.
    """
    leader = get_object_or_404(Leader, pk=pk)

    if request.method == "POST":
        leader.delete()
        messages.success(request, "🗑️ Leader deleted successfully.")
        return redirect("leader_list")

    return render(request, "leaders/leader_confirm_delete.html", {"leader": leader})


# ==============================
#  LEADER DETAIL (VIEWABLE BY EVANGELIST)
# ==============================
@login_required(login_url="login")
@user_passes_test(can_view_leaders, login_url="login")
def leader_detail_view(request, pk):
    """
    View to display all details of a specific leader.
    Viewable by Admin, Superuser, Pastor, Secretary, Evangelist.
    """
    leader = get_object_or_404(Leader, pk=pk)
    church_member = leader.church_member

    # Update time_in_service
    if leader.start_date:
        new_val = calculate_time_in_service(leader.start_date)
        if leader.time_in_service != new_val:
            leader.time_in_service = new_val
            leader.save(update_fields=["time_in_service"])

    since_created = calculate_since_created(leader.date_created)

    leader_details = [
        ("📛 Full Name", church_member.full_name),
        ("🆔 Leader ID", leader.leader_id),
        ("🆔 Member ID", church_member.member_id),
        (
            "🎂 Date of Birth",
            church_member.date_of_birth.strftime("%d %B, %Y")
            if church_member.date_of_birth
            else "----",
        ),
        ("🔢 Age", calculate_age(church_member.date_of_birth)),
        ("⚥ Gender", church_member.gender),
        ("📞 Phone Number", church_member.phone_number),
        ("📧 Email", church_member.email if church_member.email else "----"),
        ("🏠 Address", church_member.address or "----"),
        (
            "🏘️ Cell",
            f"{church_member.cell.name} ({church_member.cell.outstation.name})"
            if church_member.cell and church_member.cell.outstation
            else (
                church_member.cell.name
                if church_member.cell
                else "Not Assigned"
            ),
        ),
        ("💼 Occupation", leader.occupation),
        (
            "📅 Start Date",
            leader.start_date.strftime("%d %B, %Y") if leader.start_date else "----",
        ),
        ("⏳ Time in Service", leader.time_in_service or "----"),
        ("📋 Responsibilities", leader.responsibilities or "----"),
    ]

    # Extra outstation info for Evangelists
    if leader.occupation == "Evangelist":
        leader_details.append(
            (
                "🏞️ Outstation",
                leader.outstation.name if getattr(leader, "outstation", None) else "Not Assigned",
            )
        )

    leader_details.append(
        (
            "📅 Date Created",
            f"{localtime(leader.date_created).strftime('%d %B, %Y %I:%M %p')} ({since_created})",
        )
    )
    leader_details.extend(
        [
            ("💍 Marital Status", church_member.marital_status or "----"),
            (
                "📅 Date of Marriage",
                church_member.date_of_marriage.strftime("%d %B, %Y")
                if church_member.date_of_marriage
                else "----",
            ),
            (
                "📛 Emergency Contact Name",
                church_member.emergency_contact_name or "----",
            ),
            (
                "📞 Emergency Contact Phone",
                church_member.emergency_contact_phone or "----",
            ),
        ]
    )

    return render(
        request,
        "leaders/leader_detail.html",
        {
            "leader": leader,
            "leader_details": leader_details,
        },
    )


# ==============================
#  LEADERS HOME DASHBOARD (VIEWABLE BY EVANGELIST)
# ==============================
@login_required(login_url="login")
@user_passes_test(can_view_leaders, login_url="login")
def leaders_home(request):
    """
    Leaders Home Page:
    - Shows total active/inactive leaders
    - Graph data from get_leaders_distribution_trend()
    - Viewable by Admin, Superuser, Pastor, Secretary, Evangelist.
    """
    total_active_leaders = Leader.objects.filter(
        church_member__status="Active"
    ).count()
    total_inactive_leaders = Leader.objects.filter(
        church_member__status="Inactive"
    ).count()

    leaders_distribution_data = get_leaders_distribution_trend()

    return render(
        request,
        "leaders/leaders_home.html",
        {
            "total_active_leaders": total_active_leaders,
            "total_inactive_leaders": total_inactive_leaders,
            "leaders_distribution_data": leaders_distribution_data,
        },
    )
