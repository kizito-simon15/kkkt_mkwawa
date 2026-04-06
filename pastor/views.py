# pastor/views.py

from datetime import date
import pytz

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.timezone import now, localtime
from django.views import View

from leaders.models import Leader
from leaders.utils import get_leaders_distribution_trend
from members.models import ChurchMember
from members.utils import get_membership_distribution_analysis
from settings.models import Cell, OutStation
from .models import (
    PastorReport,
    DatesOfServices,
    VisitedLocalCongregation,
)
from .forms import (
    PastorReportForm,
    DatesOfServicesFormSet,
    VisitedLocalCongregationFormSet,
)

# ==============================
#  GLOBAL HELPERS
# ==============================

# 🌍 Set Tanzania timezone
TZ_TZ = pytz.timezone("Africa/Dar_es_Salaam")


def format_time_since(created_date):
    """
    Returns a user-friendly time format based on Tanzania timezone.
    Used in member list views.
    """
    if not created_date:
        return "N/A"

    created_date = localtime(created_date, timezone=TZ_TZ)
    current_time = localtime(now(), timezone=TZ_TZ)

    time_difference = current_time - created_date
    seconds = time_difference.total_seconds()

    if seconds < 60:
        return "Just now"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        return f"Since {minutes} minute{'s' if minutes > 1 else ''} ago"
    elif seconds < 86400:
        hours = int(seconds // 3600)
        return f"Since {hours} hour{'s' if hours > 1 else ''} ago"
    elif seconds < 604800:
        days = int(seconds // 86400)
        return f"Since {days} day{'s' if days > 1 else ''} ago"
    elif seconds < 2419200:
        weeks = int(seconds // 604800)
        return f"Since {weeks} week{'s' if weeks > 1 else ''} ago"
    elif seconds < 29030400:
        months = int(seconds // 2419200)
        return f"Since {months} month{'s' if months > 1 else ''} ago"
    else:
        years = int(seconds // 29030400)
        return f"Since {years} year{'s' if years > 1 else ''} ago"


def calculate_since_created(date_created):
    """
    Calculate the time since the record was created.
    Returns a human-readable string.
    Used in detail views.
    """
    if not date_created:
        return "N/A"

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
    Calculate age based on date of birth.
    """
    if date_of_birth:
        today = date.today()
        age = today.year - date_of_birth.year - (
            (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
        )
        return f"{age} years old"
    return "----"


def calculate_time_in_service(start_date):
    """
    Function to calculate the time in service (years, months, days).
    Used in leader list/detail views.
    """
    if not start_date:
        return ""

    today = date.today()
    years = today.year - start_date.year
    months = today.month - start_date.month
    days = today.day - start_date.day

    if days < 0:
        months -= 1
        days += 30  # approximate
    if months < 0:
        years -= 1
        months += 12

    return f"{years} years, {months} months, {days} days"


# ==============================
#  CENTRAL PERMISSION HELPER
# ==============================

def get_senior_pastor_context(request):
    """
    Helper ya ruhusa zote za Pastor:

    CASE 1: user_type == "PASTOR"
        - Tunamruhusu moja kwa moja kuingia kwenye views za pastor
        - Hata kama hajafungwa na ChurchMember / Leader
        - Tunarudisha (user, church_member au None, leader au None)

    CASE 2: user_type == "CHURCH_MEMBER"
        - Lazima awe na ChurchMember aliye Active
        - Lazima huyo ChurchMember awe na Leader
        - Na occupation ya Leader iwe miongoni mwa:
            ["Senior Pastor", "Pastor", "Parish Priest", "Mchungaji"]

    Wengine wote → PermissionDenied.
    """
    user = request.user

    if not user.is_authenticated:
        raise PermissionDenied("Please login first.")

    # 1️⃣ Akaunti ya role 'PASTOR' – mruhusu direct
    if user.user_type == "PASTOR":
        church_member = getattr(user, "church_member", None)
        leader = getattr(church_member, "leader", None) if church_member else None
        return user, church_member, leader

    # 2️⃣ Lazima awe CHURCH_MEMBER ili apewe ruhusa kwa njia ya Leader
    if user.user_type != "CHURCH_MEMBER":
        raise PermissionDenied("Access denied: this page is for the Senior Pastor only.")

    church_member = getattr(user, "church_member", None)
    if not church_member:
        raise PermissionDenied(
            "Your account is not linked to a Church Member profile. "
            "Please contact the system admin."
        )

    status = (church_member.status or "").strip().lower()
    if status != "active":
        raise PermissionDenied("Access denied: Church Member status must be 'Active'.")

    leader = getattr(church_member, "leader", None)
    if not leader:
        raise PermissionDenied("Access denied: this Church Member is not a Leader.")

    occupation = (leader.occupation or "").strip().lower()
    allowed_occupations = {
        "senior pastor",
        "pastor",
        "parish priest",
        "mchungaji",
    }
    if occupation not in allowed_occupations:
        raise PermissionDenied(
            "Access denied: only the Senior Pastor can access this page."
        )

    return user, church_member, leader


# ==============================
#  PASTOR DETAILS + PROFILE PICTURE
# ==============================


@login_required
def pastor_details(request):
    """
    View to retrieve all details of the Senior Pastor.
    - Kama ni user_type="PASTOR" bila ChurchMember:
        ataona account info na message ya kumwambia aunganishwe na profile.
    """
    user, church_member, leader = get_senior_pastor_context(request)

    # Helper function for boolean fields → returns HTML (✔️ / ❌)
    def format_boolean(value):
        return (
            '<span style="color: green; font-size: 18px;">✔️</span>'
            if value
            else '<span style="color: red; font-size: 18px;">❌</span>'
        )

    # Account Details (haya yapo hata bila ChurchMember)
    account_details = {
        "Username": user.username,
        "Email": user.email or "Not provided",
        "Phone Number": user.phone_number,
        "Date Created": user.date_created.strftime("%d %B %Y"),
    }

    membership_details = {}
    leadership_details = {}
    certificates = {}
    passport_url = None

    if church_member:
        # Membership Details
        membership_details = {
            "Full Name": church_member.full_name,
            "Member ID": church_member.member_id,
            "Date of Birth": church_member.date_of_birth.strftime("%d %B %Y")
            if church_member.date_of_birth
            else "Not Available",
            "Gender": church_member.gender,
            "Phone Number": church_member.phone_number,
            "Email": church_member.email or "Not provided",
            "Address": church_member.address,
            "Community": church_member.community.name
            if getattr(church_member, "community", None)
            else "Not Assigned",
            "Apostolic Movement": church_member.apostolic_movement.name
            if church_member.apostolic_movement
            else "Not Assigned",
            "Leader of Movement": format_boolean(
                church_member.is_the_member_a_leader_of_the_movement
            ),
            "Baptized": format_boolean(church_member.is_baptised),
            "Date of Baptism": church_member.date_of_baptism.strftime("%d %B %Y")
            if church_member.date_of_baptism
            else "Not Available",
            "Received First Communion": format_boolean(
                church_member.has_received_first_communion
            ),
            "Date of Communion": church_member.date_of_communion.strftime("%d %B %Y")
            if church_member.date_of_communion
            else "Not Available",
            "Confirmed": format_boolean(church_member.is_confirmed),
            "Date Confirmed": church_member.date_confirmed.strftime("%d %B %Y")
            if church_member.date_confirmed
            else "Not Available",
            "Marital Status": church_member.marital_status,
            "Spouse Name": church_member.spouse_name or "Not provided",
            "Number of Children": church_member.number_of_children or "Not provided",
            "Job": church_member.job,
            "Talent": church_member.talent or "Not Provided",
            "Church Services": church_member.services or "Not Involved",
            "Emergency Contact Name": church_member.emergency_contact_name,
            "Emergency Contact Phone": church_member.emergency_contact_phone,
            "Disability": church_member.disability or "None",
            "Special Interests": church_member.special_interests or "None",
        }

        # Leadership Details (kama leader yupo)
        if leader:
            leadership_details = {
                "Occupation": leader.occupation,
                "Start Date": leader.start_date.strftime("%d %B %Y")
                if leader.start_date
                else "Not Provided",
                "Committee": leader.committee,
                "Responsibilities": leader.responsibilities,
                "Education Level": leader.education_level,
                "Religious Education": leader.religious_education or "Not Provided",
                "Voluntary Service": format_boolean(leader.voluntary),
            }

        # Certificates
        certificates = {
            "Baptism Certificate": church_member.baptism_certificate.url
            if church_member.baptism_certificate
            else None,
            "First Communion Certificate": church_member.communion_certificate.url
            if church_member.communion_certificate
            else None,
            "Confirmation Certificate": church_member.confirmation_certificate.url
            if church_member.confirmation_certificate
            else None,
            "Marriage Certificate": church_member.marriage_certificate.url
            if church_member.marriage_certificate
            else None,
        }

        # Passport
        passport_url = church_member.passport.url if church_member.passport else None
    else:
        messages.error(
            request,
            "Your account is not yet linked to a Church Member profile. "
            "Please ask the admin to attach your Senior Pastor member record.",
        )

    return render(
        request,
        "pastor/pastor_details.html",
        {
            "passport_url": passport_url,
            "account_details": account_details,
            "membership_details": membership_details,
            "leadership_details": leadership_details,
            "certificates": certificates,
        },
    )


@login_required
def pastor_upload_profile_picture(request):
    """
    Allow the Senior Pastor to upload/update their profile picture
    (stored on ChurchMember.passport).
    """
    user, church_member, leader = get_senior_pastor_context(request)

    if not church_member:
        messages.error(
            request,
            "Your account is not linked to a Church Member profile. "
            "Please contact the admin before uploading a passport.",
        )
        return redirect("pastor_details")

    if request.method == "POST":
        passport_file = request.FILES.get("passport")
        if passport_file:
            church_member.passport = passport_file
            church_member.save()
            messages.success(request, "Profile picture updated successfully.")
            return redirect("pastor_details")
        else:
            messages.error(request, "Please choose an image file before uploading.")

    return render(
        request,
        "pastor/pastor_upload_profile_picture.html",
        {"church_member": church_member},
    )


# ==============================
#  CHURCH MEMBERS LISTS
# ==============================


@login_required
def pastor_church_member_list(request):
    """
    View to display and filter the list of church members, sorted alphabetically.
    Accessible only to the Senior Pastor.
    """
    user, church_member, leader = get_senior_pastor_context(request)

    name_query = request.GET.get("name", "").strip()
    gender_query = request.GET.get("gender", "").strip()
    cell_query = request.GET.get("cell", "").strip()
    outstation_query = request.GET.get("outstation", "").strip()

    church_members = (
        ChurchMember.objects.select_related("cell__outstation")
        .filter(status="Active")
        .order_by("full_name")
    )

    if name_query:
        church_members = church_members.filter(
            Q(full_name__icontains=name_query)
            | Q(member_id__icontains=name_query)
        )
    if gender_query:
        church_members = church_members.filter(gender=gender_query)
    if cell_query:
        church_members = church_members.filter(cell_id=cell_query)
    if outstation_query:
        church_members = church_members.filter(cell__outstation_id=outstation_query)

    for member in church_members:
        member.time_since_created = format_time_since(member.date_created)

    total_members = church_members.count()
    total_males = church_members.filter(gender="Male").count()
    total_females = church_members.filter(gender="Female").count()

    cells = Cell.objects.all()
    outstations = OutStation.objects.all()

    context = {
        "church_members": church_members,
        "total_members": total_members,
        "total_males": total_males,
        "total_females": total_females,
        "cells": cells,
        "outstations": outstations,
        "name_query": name_query,
        "gender_query": gender_query,
        "cell_query": cell_query,
        "outstation_query": outstation_query,
    }

    return render(request, "pastor/members/church_member_list.html", context)


@login_required
def pastor_inactive_church_member_list(request):
    """
    View to display and filter the list of 'Inactive' church members.
    Accessible only to the Senior Pastor.
    """
    user, church_member, leader = get_senior_pastor_context(request)

    name_query = request.GET.get("name", "").strip()
    gender_query = request.GET.get("gender", "").strip()
    cell_query = request.GET.get("cell", "").strip()
    outstation_query = request.GET.get("outstation", "").strip()

    church_members = (
        ChurchMember.objects.select_related("cell__outstation")
        .filter(status="Inactive")
        .order_by("full_name")
    )

    if name_query:
        church_members = church_members.filter(
            Q(full_name__icontains=name_query)
            | Q(member_id__icontains=name_query)
        )
    if gender_query:
        church_members = church_members.filter(gender=gender_query)
    if cell_query:
        church_members = church_members.filter(cell_id=cell_query)
    if outstation_query:
        church_members = church_members.filter(cell__outstation_id=outstation_query)

    for member in church_members:
        member.time_since_created = format_time_since(member.date_created)

    total_members = church_members.count()
    total_males = church_members.filter(gender="Male").count()
    total_females = church_members.filter(gender="Female").count()

    cells = Cell.objects.all()
    outstations = OutStation.objects.all()

    context = {
        "church_members": church_members,
        "total_members": total_members,
        "total_males": total_males,
        "total_females": total_females,
        "cells": cells,
        "outstations": outstations,
        "name_query": name_query,
        "gender_query": gender_query,
        "cell_query": cell_query,
        "outstation_query": outstation_query,
    }

    return render(request, "pastor/members/church_member_list.html", context)


@login_required
def pastor_members_home(request):
    """
    Members Home Page:
    - Displays total active and inactive members in summary boxes.
    - Fetches membership distribution data for the graphs.
    - Only accessible to a Senior Pastor.
    """
    user, church_member, leader = get_senior_pastor_context(request)

    total_active_members = ChurchMember.objects.filter(status="Active").count()
    total_inactive_members = ChurchMember.objects.filter(status="Inactive").count()

    membership_distribution_data = get_membership_distribution_analysis()

    return render(
        request,
        "pastor/members/members_home.html",
        {
            "total_active_members": total_active_members,
            "total_inactive_members": total_inactive_members,
            "membership_distribution_data": membership_distribution_data,
        },
    )


@login_required
def pastor_church_member_detail(request, pk):
    """
    View to retrieve and display details of a specific ChurchMember.
    Only accessible by Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    church_member = get_object_or_404(ChurchMember, pk=pk)
    since_created = calculate_since_created(getattr(church_member, "date_created", None))

    def format_boolean(value):
        return "✅" if bool(value) else "❌"

    def safe_date(d):
        return d.strftime("%d %B, %Y") if d else "----"

    def safe_str(v):
        return v if v not in (None, "",) else "----"

    # =========================
    # Documents (SAFE)
    # =========================
    baptism_cert = getattr(church_member, "baptism_certificate", None)
    confirmation_cert = getattr(church_member, "confirmation_certificate", None)
    marriage_cert = getattr(church_member, "marriage_certificate", None)

    documents = {
        "📜 Baptism Certificate": (baptism_cert.url if baptism_cert else None),
        "🕊️ Confirmation Certificate": (confirmation_cert.url if confirmation_cert else None),
        "💍 Marriage Certificate": (marriage_cert.url if marriage_cert else None),
    }

    # =========================
    # Community / Cell safe display
    # (kwako inaweza kuwa community au cell)
    # =========================
    community = getattr(church_member, "community", None)
    cell = getattr(church_member, "cell", None)

    if community and getattr(community, "zone", None):
        community_display = f"{community.name} ({community.zone.name})"
    elif community:
        community_display = f"{community.name}"
    elif cell and getattr(cell, "outstation", None):
        community_display = f"{cell.name} ({cell.outstation.name})"
    elif cell:
        community_display = f"{cell.name}"
    else:
        community_display = "----"

    # =========================
    # Status safe
    # =========================
    status_val = getattr(church_member, "status", None)
    status_display = {
        "Active": "✅ Active",
        "Pending": "⏳ Pending",
        "Inactive": "❌ Inactive",
    }.get(status_val, "----")

    # =========================
    # Details (SAFE on missing fields)
    # =========================
    dob = getattr(church_member, "date_of_birth", None)

    details = {
        "👤 Full Name": safe_str(getattr(church_member, "full_name", None)),
        "🆔 Member ID": safe_str(getattr(church_member, "member_id", None)),
        "🎂 Date of Birth": safe_date(dob),
        "🔢 Age": calculate_age(dob) if dob else "----",
        "⚥ Gender": safe_str(getattr(church_member, "gender", None)),
        "📞 Phone Number": safe_str(
            getattr(church_member, "phone_number", None) or getattr(church_member, "phone", None)
        ),
        "📧 Email": safe_str(getattr(church_member, "email", None)),
        "🏠 Address": safe_str(getattr(church_member, "address", None)),
        "🏘️ Community / Cell": community_display,
        "🔘 Status": status_display,
        "📅 Date Created": (
            f"{localtime(getattr(church_member, 'date_created', None)).strftime('%d %B, %Y %I:%M %p')} ({since_created})"
            if getattr(church_member, "date_created", None)
            else "----"
        ),

        # Sacraments
        "🌊 Baptized": format_boolean(getattr(church_member, "is_baptised", False)),
        "🗓️ Date of Baptism": safe_date(getattr(church_member, "date_of_baptism", None)),
        "🕊️ Confirmed": format_boolean(getattr(church_member, "is_confirmed", False)),
        "🗓️ Date of Confirmation": safe_date(getattr(church_member, "date_confirmed", None)),

        # Marriage (SAFE)
        "💍 Marital Status": safe_str(getattr(church_member, "marital_status", None)),
        "❤️ Spouse Name": safe_str(getattr(church_member, "spouse_name", None)),
        "👶 Number of Children": safe_str(getattr(church_member, "number_of_children", None)),
        "🗓️ Date of Marriage": safe_date(getattr(church_member, "date_of_marriage", None)),

        # Additional (SAFE)
        "💼 Job": safe_str(getattr(church_member, "job", None) or getattr(church_member, "occupation", None)),
        "🎨 Talent": safe_str(getattr(church_member, "talent", None)),
        "🙏 Services": safe_str(getattr(church_member, "services", None)),
        "📛 Emergency Contact Name": safe_str(getattr(church_member, "emergency_contact_name", None)),
        "📞 Emergency Contact Phone": safe_str(getattr(church_member, "emergency_contact_phone", None)),
        "♿ Disability": safe_str(getattr(church_member, "disability", None)),
        "🌟 Special Interests": safe_str(getattr(church_member, "special_interests", None)),

        # Apostolic Movement (SAFE)
        "🕊️ Apostolic Movement": (
            getattr(getattr(church_member, "apostolic_movement", None), "name", None) or "----"
        ),
        "👑 Is Leader of Movement?": format_boolean(
            getattr(church_member, "is_the_member_a_leader_of_the_movement", False)
        ),
    }

    # ✅ Endesha render yako kama kawaida (hakikisha template/context yako ni sahihi)
    return render(
        request,
        "pastor/pastor_church_member_detail.html",
        {
            "user": user,
            "church_member_user": church_member_user,
            "leader_user": leader_user,
            "church_member": church_member,
            "details": details,
            "documents": documents,
        },
    )

    return render(
        request,
        "pastor/members/church_member_detail.html",
        {
            "church_member": church_member,
            "details": details,
            "documents": documents,
        },
    )


# ==============================
#  LEADERS LISTS + DETAILS
# ==============================


@login_required
def pastor_leader_list_view(request):
    """
    View to display a list of leaders with search and filtering options.
    Accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    search_name = request.GET.get("search_name", "").strip()
    search_gender = request.GET.get("search_gender", "")
    search_occupation = request.GET.get("search_occupation", "")
    search_cell = request.GET.get("search_cell", "")
    search_outstation = request.GET.get("search_outstation", "")

    leaders = Leader.objects.filter(
        church_member__status="Active"
    ).order_by("church_member__full_name")

    # Update time in service for each leader
    for leader in leaders:
        if leader.start_date:
            leader.time_in_service = calculate_time_in_service(leader.start_date)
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
        leaders = leaders.filter(
            church_member__cell__outstation_id=search_outstation
        )

    total_leaders = leaders.count()
    total_male = leaders.filter(church_member__gender="Male").count()
    total_female = leaders.filter(church_member__gender="Female").count()

    all_cells = Cell.objects.all()
    all_outstations = OutStation.objects.all()

    all_occupations = [choice[0] for choice in Leader.OCCUPATION_CHOICES]

    return render(
        request,
        "pastor/leaders/leader_list.html",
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


@login_required
def pastor_inactive_leader_list_view(request):
    """
    View to display a list of inactive leaders with search and filtering options.
    Accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    search_name = request.GET.get("search_name", "").strip()
    search_gender = request.GET.get("search_gender", "")
    search_occupation = request.GET.get("search_occupation", "")
    search_cell = request.GET.get("search_cell", "")
    search_outstation = request.GET.get("search_outstation", "")

    leaders = Leader.objects.filter(
        church_member__status="Inactive"
    ).order_by("church_member__full_name")

    for leader in leaders:
        if leader.start_date:
            leader.time_in_service = calculate_time_in_service(leader.start_date)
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
        leaders = leaders.filter(
            church_member__cell__outstation_id=search_outstation
        )

    total_leaders = leaders.count()
    total_male = leaders.filter(church_member__gender="Male").count()
    total_female = leaders.filter(church_member__gender="Female").count()

    all_cells = Cell.objects.all()
    all_outstations = OutStation.objects.all()
    all_occupations = [choice[0] for choice in Leader.OCCUPATION_CHOICES]

    return render(
        request,
        "pastor/leaders/inactive_leader_list.html",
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


@login_required
def pastor_leader_detail_view(request, pk):
    """
    View to display all details of a specific leader.
    Only accessible to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    leader = get_object_or_404(Leader, pk=pk)
    church_member = leader.church_member

    if getattr(leader, "start_date", None):
        leader.time_in_service = calculate_time_in_service(leader.start_date)
        leader.save(update_fields=["time_in_service"])

    since_created = calculate_since_created(getattr(leader, "date_created", None))

    def format_boolean(value):
        return "✅" if value else "❌"

    def safe_value(value):
        return value if value not in [None, "", []] else "----"

    def safe_date(value):
        return value.strftime("%d %B, %Y") if value else "----"

    leader_details = [
        ("📛 Full Name", safe_value(getattr(church_member, "full_name", None))),
        ("🆔 Leader ID", safe_value(getattr(leader, "leader_id", None))),
        ("🆔 Member ID", safe_value(getattr(church_member, "member_id", None))),
        ("🎂 Date of Birth", safe_date(getattr(church_member, "date_of_birth", None))),
        ("🔢 Age", calculate_age(getattr(church_member, "date_of_birth", None))),
        ("⚥ Gender", safe_value(getattr(church_member, "gender", None))),
        ("📞 Phone Number", safe_value(getattr(church_member, "phone_number", None))),
        ("📧 Email", safe_value(getattr(church_member, "email", None))),
        ("🏠 Address", safe_value(getattr(church_member, "address", None))),
        (
            "📅 Date Created",
            f"{localtime(leader.date_created).strftime('%d %B, %Y %I:%M %p')} ({since_created})"
            if getattr(leader, "date_created", None)
            else "----",
        ),
        ("📅 Start Date", safe_date(getattr(leader, "start_date", None))),
        ("⏳ Time in Service", safe_value(getattr(leader, "time_in_service", None))),
        ("🏢 Committee", safe_value(getattr(leader, "committee", None))),
        ("📋 Responsibilities", safe_value(getattr(leader, "responsibilities", None))),
        ("🎓 Education Level", safe_value(getattr(leader, "education_level", None))),
        ("✝️ Religious Education", safe_value(getattr(leader, "religious_education", None))),
        ("💰 Compensation/Allowance", safe_value(getattr(leader, "compensation_allowance", None))),
        ("🙌 Voluntary", format_boolean(getattr(leader, "voluntary", False))),
        ("💍 Marital Status", safe_value(getattr(church_member, "marital_status", None))),
        ("❤️ Spouse Name", safe_value(getattr(church_member, "spouse_name", None))),
        ("👶 Number of Children", safe_value(getattr(church_member, "number_of_children", None))),
        ("📛 Emergency Contact Name", safe_value(getattr(church_member, "emergency_contact_name", None))),
        ("📞 Emergency Contact Phone", safe_value(getattr(church_member, "emergency_contact_phone", None))),
        ("🎭 Talent", safe_value(getattr(church_member, "talent", None))),
        ("🌟 Special Interests", safe_value(getattr(church_member, "special_interests", None))),
    ]

    return render(
        request,
        "pastor/leaders/leader_detail.html",
        {
            "leader": leader,
            "leader_details": leader_details,
        },
    )


@login_required
def pastor_leaders_home(request):
    """
    Leaders Home Page:
    - Displays total active/inactive leaders.
    - Fetches distribution data for the line chart.
    - Accessible only by Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    total_active_leaders = Leader.objects.filter(
        church_member__status="Active"
    ).count()
    total_inactive_leaders = Leader.objects.filter(
        church_member__status="Inactive"
    ).count()

    leaders_distribution_data = get_leaders_distribution_trend()

    return render(
        request,
        "pastor/leaders/leaders_home.html",
        {
            "total_active_leaders": total_active_leaders,
            "total_inactive_leaders": total_inactive_leaders,
            "leaders_distribution_data": leaders_distribution_data,
        },
    )


# ==============================
#  CHATBOT
# ==============================


@login_required
def pastor_chatbot_view(request):
    """
    Chatbot view accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    faq = {
        "How can I see my details?": (
            "You can see your details by simply pressing the dashboard details box, or "
            "using the sidebar by pressing the toggle button and then pressing the details button, "
            "or using the arrow icon located at the bottom right-hand side of your viewport by pressing it "
            "and then selecting the details button."
        ),
        "How can I see the posts?": (
            "You can see and create posts by just pressing the Posts box in your dashboard, "
            "or pressing the toggle button of the sidebar located at the top-left-hand side, "
            "then pressing the posts button, or using the bottom bar by pressing the arrow icon located "
            "at the bottom right-hand side, then pressing the posts button."
        ),
        "How can I see the notifications?": (
            "You can see the notifications by pressing the notifications button on your dashboard, "
            "the sidebar toggle button, or the bottom bar arrow icon."
        ),
        "How can I see my tithe history?": (
            "You can see your tithe history by pressing the tithe history button on your dashboard, "
            "the sidebar toggle button, or the bottom bar arrow icon."
        ),
        "How can I create my posts?": (
            "You can create posts by going to the posts list and then pressing the create new post button. "
            "You will visit the page for creating a post. Note that you cannot update or delete your post. "
            "Make sure your posts are related to religious matters."
        ),
        "How can I get more support?": (
            "You can get more support by contacting the church directly via email at "
            "<a href='mailto:kigangomkwawa123@gmail.com'>kigangomkwawa123@gmail.com</a> or by calling "
            "<a href='tel:+255767972343'>+255767972343</a>."
        ),
        "Where can I get services like this?": (
            "You can get services like this by contacting Kizitasoft Company Limited at "
            "<a href='tel:+255762023662'>+255762023662</a>, <a href='tel:+255741943155'>+255741943155</a>, "
            "or <a href='tel:+255763968849'>+255763968849</a>. You can also reach them via email at "
            "<a href='mailto:kizitasoft805@gmail.com'>kizitasoft805@gmail.com</a> or "
            "<a href='mailto:kizitasoft@gmail.com'>kizitasoft@gmail.com</a>."
        ),
    }

    context = {
        "user": user,
        "faq": faq,
    }
    return render(request, "pastor/churchmember/chatbot.html", context)


# ==============================
#  PASTOR REPORT (STATISTICS)
# ==============================


@login_required
def pastor_report(request):
    """
    Generates a comprehensive statistics report for the pastor.
    Accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    total_active_members = ChurchMember.objects.filter(status="Active").count()
    total_inactive_members = ChurchMember.objects.filter(status="Inactive").count()

    active_baptized = ChurchMember.objects.filter(
        status="Active", is_baptised=True
    ).count()
    active_unbaptized = ChurchMember.objects.filter(
        status="Active", is_baptised=False
    ).count()

    active_confirmed = ChurchMember.objects.filter(
        status="Active", date_confirmed__isnull=False
    ).count()
    active_unconfirmed = ChurchMember.objects.filter(
        status="Active", date_confirmed__isnull=True
    ).count()

    active_married_male = ChurchMember.objects.filter(
        status="Active", marital_status="Married", gender="Male"
    ).count()
    inactive_unmarried_male = ChurchMember.objects.filter(
        status="Inactive",
        marital_status__in=["Single", "Divorced", "Widowed"],
        gender="Male",
    ).count()
    active_married_female = ChurchMember.objects.filter(
        status="Active", marital_status="Married", gender="Female"
    ).count()
    inactive_unmarried_female = ChurchMember.objects.filter(
        status="Inactive",
        marital_status__in=["Single", "Divorced", "Widowed"],
        gender="Female",
    ).count()

    total_outstations = OutStation.objects.count()
    total_cells = Cell.objects.count()

    outstations = OutStation.objects.all()
    outstation_stats = []
    for o in outstations:
        members_in_outstation = ChurchMember.objects.filter(
            cell__outstation=o
        )

        outstation_baptized = members_in_outstation.filter(
            is_baptised=True
        ).count()
        outstation_unbaptized = members_in_outstation.filter(
            is_baptised=False
        ).count()
        outstation_confirmed = members_in_outstation.filter(
            date_confirmed__isnull=False
        ).count()
        outstation_unconfirmed = members_in_outstation.filter(
            date_confirmed__isnull=True
        ).count()
        outstation_married_male = members_in_outstation.filter(
            marital_status="Married", gender="Male"
        ).count()
        outstation_unmarried_male = members_in_outstation.filter(
            marital_status__in=["Single", "Divorced", "Widowed"],
            gender="Male",
        ).count()
        outstation_married_female = members_in_outstation.filter(
            marital_status="Married", gender="Female"
        ).count()
        outstation_unmarried_female = members_in_outstation.filter(
            marital_status__in=["Single", "Divorced", "Widowed"],
            gender="Female",
        ).count()
        active_leaders_in_outstation = members_in_outstation.filter(
            status="Active", leader__isnull=False
        ).count()

        outstation_stats.append(
            {
                "outstation": o,
                "outstation_baptized": outstation_baptized,
                "outstation_unbaptized": outstation_unbaptized,
                "outstation_confirmed": outstation_confirmed,
                "outstation_unconfirmed": outstation_unconfirmed,
                "outstation_married_male": outstation_married_male,
                "outstation_unmarried_male": outstation_unmarried_male,
                "outstation_married_female": outstation_married_female,
                "outstation_unmarried_female": outstation_unmarried_female,
                "active_leaders_in_outstation": active_leaders_in_outstation,
            }
        )

    cells = Cell.objects.select_related("outstation").all()
    cell_stats = []
    for c in cells:
        members_in_cell = ChurchMember.objects.filter(cell=c)

        cell_baptized = members_in_cell.filter(is_baptised=True).count()
        cell_unbaptized = members_in_cell.filter(is_baptised=False).count()
        cell_confirmed = members_in_cell.filter(
            date_confirmed__isnull=False
        ).count()
        cell_unconfirmed = members_in_cell.filter(
            date_confirmed__isnull=True
        ).count()
        cell_married_male = members_in_cell.filter(
            marital_status="Married", gender="Male"
        ).count()
        cell_unmarried_male = members_in_cell.filter(
            marital_status__in=["Single", "Divorced", "Widowed"],
            gender="Male",
        ).count()
        cell_married_female = members_in_cell.filter(
            marital_status="Married", gender="Female"
        ).count()
        cell_unmarried_female = members_in_cell.filter(
            marital_status__in=["Single", "Divorced", "Widowed"],
            gender="Female",
        ).count()
        active_leaders_in_cell = members_in_cell.filter(
            status="Active", leader__isnull=False
        ).count()

        display_name = f"{c.name} ({c.outstation.name})"

        cell_stats.append(
            {
                "cell": c,
                "display_name": display_name,
                "cell_baptized": cell_baptized,
                "cell_unbaptized": cell_unbaptized,
                "cell_confirmed": cell_confirmed,
                "cell_unconfirmed": cell_unconfirmed,
                "cell_married_male": cell_married_male,
                "cell_unmarried_male": cell_unmarried_male,
                "cell_married_female": cell_married_female,
                "cell_unmarried_female": cell_unmarried_female,
                "active_leaders_in_cell": active_leaders_in_cell,
            }
        )

    overall_active_leaders = ChurchMember.objects.filter(
        status="Active", leader__isnull=False
    ).count()
    overall_inactive_leaders = ChurchMember.objects.filter(
        status="Inactive", leader__isnull=False
    ).count()

    context = {
        "total_active_members": total_active_members,
        "total_inactive_members": total_inactive_members,
        "active_baptized": active_baptized,
        "active_unbaptized": active_unbaptized,
        "active_confirmed": active_confirmed,
        "active_unconfirmed": active_unconfirmed,
        "active_married_male": active_married_male,
        "inactive_unmarried_male": inactive_unmarried_male,
        "active_married_female": active_married_female,
        "inactive_unmarried_female": inactive_unmarried_female,
        "total_outstations": total_outstations,
        "total_cells": total_cells,
        "outstation_stats": outstation_stats,
        "cell_stats": cell_stats,
        "overall_active_leaders": overall_active_leaders,
        "overall_inactive_leaders": overall_inactive_leaders,
    }

    return render(request, "pastor/pastor_report.html", context)


# ==============================
#  PASTOR REPORT CRUD (FORMS)
# ==============================


class PastorReportCreateView(LoginRequiredMixin, View):
    """
    A single view for both creating and updating a PastorReport.
    If 'pk' is provided, we load that PastorReport for update;
    otherwise, we create a new one.
    After saving, redirects to 'pastor_report_detail'.
    Accessible only to Senior Pastor.
    """

    template_name = "pastor/pastor_report_form.html"

    def user_is_senior_pastor(self, request):
        # just enforce our central helper
        get_senior_pastor_context(request)

    def get_object(self, pk):
        """Fetches an existing PastorReport or returns None if pk is None."""
        if pk is not None:
            return get_object_or_404(PastorReport, pk=pk)
        return None

    def get(self, request, pk=None, *args, **kwargs):
        self.user_is_senior_pastor(request)

        instance = self.get_object(pk)

        if instance:
            report_form = PastorReportForm(instance=instance)
            dates_formset = DatesOfServicesFormSet(prefix="dates", instance=instance)
            congregations_formset = VisitedLocalCongregationFormSet(
                prefix="congregations", instance=instance
            )
        else:
            report_form = PastorReportForm()
            dates_formset = DatesOfServicesFormSet(
                prefix="dates", queryset=DatesOfServices.objects.none()
            )
            congregations_formset = VisitedLocalCongregationFormSet(
                prefix="congregations",
                queryset=VisitedLocalCongregation.objects.none(),
            )

        return render(
            request,
            self.template_name,
            {
                "report_form": report_form,
                "dates_formset": dates_formset,
                "congregations_formset": congregations_formset,
                "instance": instance,
            },
        )

    def post(self, request, pk=None, *args, **kwargs):
        self.user_is_senior_pastor(request)

        instance = self.get_object(pk)

        if instance:
            report_form = PastorReportForm(request.POST, instance=instance)
            dates_formset = DatesOfServicesFormSet(
                request.POST, prefix="dates", instance=instance
            )
            congregations_formset = VisitedLocalCongregationFormSet(
                request.POST, prefix="congregations", instance=instance
            )
        else:
            report_form = PastorReportForm(request.POST)
            dates_formset = DatesOfServicesFormSet(request.POST, prefix="dates")
            congregations_formset = VisitedLocalCongregationFormSet(
                request.POST, prefix="congregations"
            )

        if (
            report_form.is_valid()
            and dates_formset.is_valid()
            and congregations_formset.is_valid()
        ):
            saved_report = report_form.save()
            dates_formset.instance = saved_report
            congregations_formset.instance = saved_report
            dates_formset.save()
            congregations_formset.save()

            if instance:
                messages.success(request, "Pastor Report updated successfully!")
            else:
                messages.success(request, "Pastor Report created successfully!")

            return redirect("pastor_report_detail", pk=saved_report.pk)

        return render(
            request,
            self.template_name,
            {
                "report_form": report_form,
                "dates_formset": dates_formset,
                "congregations_formset": congregations_formset,
                "instance": instance,
            },
        )


@login_required
def all_reports(request):
    """
    Displays a simple list of all PastorReport records,
    newest first. Accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    reports = PastorReport.objects.select_related("year").order_by("-date_created")

    return render(request, "pastor/all_reports.html", {"reports": reports})


@login_required
def pastor_report_detail(request, pk):
    """
    Retrieves a single PastorReport by its pk
    and displays it in a detailed block structure.
    Accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    report = get_object_or_404(
        PastorReport.objects.select_related("year").prefetch_related(
            "dates_of_services", "visited_congregations"
        ),
        pk=pk,
    )

    return render(request, "pastor/pastor_report_detail.html", {"reports": [report]})


@login_required
def pastor_report_delete(request, pk):
    """
    Deletes a single PastorReport after confirming.
    Accessible only to Senior Pastor.
    """
    user, church_member_user, leader_user = get_senior_pastor_context(request)

    report = get_object_or_404(PastorReport, pk=pk)

    if request.method == "POST":
        report.delete()
        messages.success(request, "Pastor report deleted successfully!")
        return redirect("all_reports")

    return render(
        request,
        "pastor/pastor_report_confirm_delete.html",
        {"report": report},
    )
