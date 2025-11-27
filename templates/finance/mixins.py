# finance/mixins.py
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin

class FinanceChairRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    login_url = "login"
    def test_func(self):
        u = self.request.user
        return u.is_authenticated and u.groups.filter(name="Finance Chair").exists()
