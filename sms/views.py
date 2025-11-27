# sms/views.py
import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages as dj_messages

from sms.models import SentSMS
from sms.utils import check_sms_balance, check_sms_status

# ✅ Allow only Admins & Superusers
def is_admin_or_superuser(user):
    return user.is_authenticated and (user.is_superuser or getattr(user, "user_type", "") == "ADMIN")


# -----------------------------------------
# Utility helpers
# -----------------------------------------
def _normalize_balance(value):
    """Make the API balance readable for the UI."""
    if isinstance(value, (int, float, str)):
        return value
    if isinstance(value, dict):
        err = value.get("error")
        if err:
            return f"Error: {err}"
        return value
    return "N/A"


def _extract_status(api_response):
    """
    Normalize delivery report from NextSMS v2.
    Handles shapes like:
      {"results": [{"status": {"groupName": "DELIVERED", ...}}]}
      or {"messages": [{"status": {"name": "ENROUTE"}}]}
    """
    try:
        data = api_response.get("data") or api_response
        if not isinstance(data, dict):
            return "UNKNOWN"

        # Try common fields
        for key in ("results", "messages", "reports", "data", "items"):
            group = data.get(key)
            if isinstance(group, list) and group:
                st = group[0].get("status")
                if isinstance(st, dict):
                    return st.get("name") or st.get("groupName") or st.get("description") or "UNKNOWN"
                elif isinstance(st, str):
                    return st
        # Fallback: maybe status at top-level
        if "status" in data:
            st = data["status"]
            if isinstance(st, dict):
                return st.get("name") or st.get("groupName") or "UNKNOWN"
            return str(st)
    except Exception as e:
        logging.warning("Status parse error: %s", e)
    return "UNKNOWN"


def _update_and_collect_sms_records():
    """
    Fetches all SentSMS records, refreshes their statuses via NextSMS,
    and returns formatted rows for templates.
    """
    rows = []
    for sms in SentSMS.objects.all().order_by("-sent_at"):
        phone = sms.phone_number or ""
        req_id = sms.request_id or ""
        status_str = sms.status

        if req_id:
            api_resp = check_sms_status(message_id=req_id, to=phone)
            if api_resp.get("success"):
                new_status = _extract_status(api_resp)
                if new_status and new_status != sms.status:
                    sms.status = new_status
                    sms.save(update_fields=["status"])
                    status_str = new_status
            else:
                # Could be API/network error
                status_str = "ERROR"

        rows.append({
            "id": sms.id,
            "sent_at": sms.sent_at.strftime("%Y-%m-%d %H:%M:%S") if sms.sent_at else "",
            "name": getattr(sms.recipient, "full_name", None) or getattr(sms.recipient, "name", None) or "-",
            "phone": phone,
            "message": sms.message,
            "status": status_str,
        })
    return rows


# -----------------------------------------
# Admin Views
# -----------------------------------------
@login_required
@user_passes_test(is_admin_or_superuser, login_url="login")
def sms_status_view(request):
    """Shows all sent SMS messages, with updated statuses."""
    balance = _normalize_balance(check_sms_balance())
    messages_info = _update_and_collect_sms_records()
    context = {
        "balance": balance,
        "total_sent_sms": len(messages_info),
        "messages_info": messages_info,
    }
    return render(request, "sms/sms_status.html", context)


@login_required
@user_passes_test(is_admin_or_superuser, login_url="login")
def delete_sms(request, sms_id):
    sms = get_object_or_404(SentSMS, id=sms_id)
    if request.method == "POST":
        sms.delete()
        dj_messages.success(request, "📩 SMS deleted successfully!")
        return redirect("sms_status")
    return render(request, "sms/delete_sms_confirm.html", {"sms": sms})


@login_required
@user_passes_test(is_admin_or_superuser, login_url="login")
def delete_all_sms(request):
    if request.method == "POST":
        SentSMS.objects.all().delete()
        dj_messages.success(request, "📩 All SMS messages deleted successfully!")
        return redirect("sms_status")
    return render(request, "sms/delete_all_confirm.html")


# -----------------------------------------
# Secretary Views
# -----------------------------------------
@login_required
def secretary_sms_status_view(request):
    """Secretary view: shows sent SMS with current delivery status."""
    balance = _normalize_balance(check_sms_balance())
    messages_info = _update_and_collect_sms_records()
    context = {
        "balance": balance,
        "total_sent_sms": len(messages_info),
        "messages_info": messages_info,
    }
    return render(request, "secretary/sms/sms_status.html", context)


@login_required
def secretary_delete_sms(request, sms_id):
    sms = get_object_or_404(SentSMS, id=sms_id)
    if request.method == "POST":
        sms.delete()
        dj_messages.success(request, "📩 SMS deleted successfully!")
        return redirect("secretary_sms_status")
    return render(request, "secretary/sms/delete_sms_confirm.html", {"sms": sms})


@login_required
def secretary_delete_all_sms(request):
    if request.method == "POST":
        SentSMS.objects.all().delete()
        dj_messages.success(request, "📩 All SMS messages deleted successfully!")
        return redirect("secretary_sms_status")
    return render(request, "secretary/sms/delete_all_confirm.html")
