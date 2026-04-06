# accounts/decorators.py

from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps

from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect

def church_member_required(view_func):
    """
    Decorator to ensure the view is accessible only by Church Members and equivalent roles.
    Redirects to login (or another safe page) if the user is not permitted.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        allowed_roles = [
            "CHURCH_MEMBER",
            "MEMBER",
            "PASTOR",
            "EVANGELIST",
            "SECRETARY",
            "TREASURER",
            "FINANCE_CHAIR",
            "CHAIRPERSON",
        ]

        if request.user.is_authenticated and request.user.user_type in allowed_roles:
            return view_func(request, *args, **kwargs)
        else:
            messages.error(request, "❌ You are not authorized to access this page.")
            return redirect("login")  # Redirect unauthorized users to login

    return _wrapped_view



def admin_required(view_func):
    """
    Decorator to restrict access to Admins and Superusers only.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if request.user.is_authenticated and (request.user.user_type == 'ADMIN' or request.user.is_superuser):
            return view_func(request, *args, **kwargs)
        else:
            messages.error(request, "🚫 You are not authorized to access this page.")
            return redirect('login')  # Redirect unauthorized users to the member dashboard
    return _wrapped_view

# accounts/decorators.py (ongeza chini)
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required

def _role(user) -> str:
    return (getattr(user, "user_type", "") or "").strip().upper().replace(" ", "_")

def evangelist_required(view_func):
    """
    Evangelist-only (na superuser).
    Inatoa 403 (PermissionDenied) kama si evangelist.
    """
    @wraps(view_func)
    @login_required(login_url="login")
    def _wrapped_view(request, *args, **kwargs):
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)

        if _role(request.user) == "EVANGELIST":
            return view_func(request, *args, **kwargs)

        # kama unatumia leader occupation pia, unaweza kuongeza hapa baadaye
        raise PermissionDenied("Evangelist only.")
    return _wrapped_view


def leaders_members_news_required(view_func):
    """
    Ruhusu kuona Leaders/Members/News kwa roles: ADMIN, PASTOR, SECRETARY, EVANGELIST, FINANCE_CHAIR, SUPERUSER
    """
    @wraps(view_func)
    @login_required(login_url="login")
    def _wrapped_view(request, *args, **kwargs):
        if request.user.is_superuser:
            return view_func(request, *args, **kwargs)

        allowed = {"ADMIN", "PASTOR", "SECRETARY", "EVANGELIST", "FINANCE_CHAIR"}
        if _role(request.user) in allowed:
            return view_func(request, *args, **kwargs)

        raise PermissionDenied("Not allowed.")
    return _wrapped_view
