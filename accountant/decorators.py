# accountant/decorators.py

from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect
from django.core.exceptions import PermissionDenied


def parish_treasurer_required(view_func):
    """
    Ruhusu:
    - Superuser
    - ADMIN
    - TREASURER
    - ACCOUNTANT
    - FINANCE_CHAIR
    - FINANCE_MANAGER
    - FINANCE_SECRETARY
    - PARISH_TREASURER
    - au CHURCH_MEMBER ambaye leader wake ni 'Parish Treasurer'

    Badala ya 403, tunamwonyesha ujumbe na kumrudisha sehemu salama.
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = request.user

        if not user.is_authenticated:
            messages.error(request, "⚠️ Tafadhali login kwanza.")
            return redirect("login")

        role = (getattr(user, "user_type", "") or "").strip().upper()

        finance_roles = {
            "ADMIN",
            "TREASURER",
            "ACCOUNTANT",
            "FINANCE_CHAIR",
            "FINANCE_MANAGER",
            "FINANCE_SECRETARY",
            "PARISH_TREASURER",
        }

        allowed = False

        # 1️⃣ Superuser & finance roles
        if user.is_superuser or role in finance_roles:
            allowed = True

        # 2️⃣ CHURCH_MEMBER aliye leader 'Parish Treasurer'
        if not allowed and role in {"MEMBER", "CHURCH_MEMBER"}:
            member = getattr(user, "church_member", None)
            leader = getattr(member, "leader", None) if member else None
            occupation = (getattr(leader, "occupation", "") or "").lower()
            if occupation == "parish treasurer":
                allowed = True

        if not allowed:
            messages.error(
                request,
                "🚫 Huna ruhusa ya kufungua ukurasa huu. "
                "Tumia akaunti ya Mweka Hazina/Mhasibu au wasiliana na admin.",
            )
            # unaweza kubadilisha upeleke 'member_dashboard' kama unapenda
            return redirect("login")

        return view_func(request, *args, **kwargs)

    return _wrapped


def finance_chair_required(view_func):
    """
    Ruhusu:
    - Superuser
    - user_type == 'FINANCE_CHAIR'
    - au Leader mwenye occupation = 'Finance Chairperson'
    """
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        user = request.user

        if not user.is_authenticated:
            # Hapa tunatumia PermissionDenied ili ipitie kwenye global 403 handler yako
            raise PermissionDenied

        # Superuser apite popote
        if user.is_superuser:
            return view_func(request, *args, **kwargs)

        # Kulingana na user_type kwenye CustomUser
        if (getattr(user, "user_type", "") or "").upper() == "FINANCE_CHAIR":
            return view_func(request, *args, **kwargs)

        # Kulingana na Leadership
        church_member = getattr(user, "church_member", None)
        leader = getattr(church_member, "leader", None) if church_member else None
        if leader and leader.occupation == "Finance Chairperson":
            return view_func(request, *args, **kwargs)

        # Kama haijatimia mojawapo ya hayo
        raise PermissionDenied

    return _wrapped

