from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect

def finance_user_required(view_func):
    """
    🚀 Decorator ya kisasa kwa maeneo yote ya kifedha.
    Inaruhusu watumiaji wenye roles zifuatazo pekee:
      - ADMIN
      - TREASURER
      - FINANCE_CHAIR
      - ACCOUNTANT
      - FINANCE_SECRETARY
      - PARISH_TREASURER
      - superuser

    Ikiwa si mmoja wao, atarudishwa login page na ataonyeshwa ujumbe mzuri badala ya 403 Forbidden.
    """
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        user = request.user

        # Hakikisha amelogin
        if not user.is_authenticated:
            messages.warning(request, "⚠️ Tafadhali login kwanza ili kuendelea.")
            return redirect("login")

        # Ruhusa kwa roles maalum
        allowed_roles = {
            "ADMIN",
            "TREASURER",
            "FINANCE_CHAIR",
            "ACCOUNTANT",
            "FINANCE_SECRETARY",
            "PARISH_TREASURER",
        }

        # Normalize role name
        role = (getattr(user, "user_type", "") or "").strip().upper()

        # Ruhusu superuser au role iliyoruhusiwa
        if user.is_superuser or role in allowed_roles:
            print(f"✅ Access granted to {user.username} ({role})")
            return view_func(request, *args, **kwargs)

        # Kama hana ruhusa
        print(f"🚫 Access denied to {user.username} ({role})")
        messages.error(
            request,
            "🚫 Huna ruhusa ya kufikia eneo la kifedha. Tafadhali wasiliana na Admin kwa ruhusa zaidi."
        )
        return redirect("login")

    return _wrapped_view

