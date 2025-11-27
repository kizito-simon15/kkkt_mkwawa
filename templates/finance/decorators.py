# finance/decorators.py
from django.contrib.auth.decorators import user_passes_test

def is_finance_chair(user):
    return user.is_authenticated and user.groups.filter(name="Finance Chair").exists()

def finance_chair_required(view_func):
    return user_passes_test(is_finance_chair, login_url="login")(view_func)
