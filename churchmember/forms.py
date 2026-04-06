from django import forms
from django.utils.timezone import now
from settings.models import Year
from finance.models import Pledge


class MemberPledgeForm(forms.ModelForm):
    """
    Form ya msharika kujitengenezea pledge yake mwenyewe.
    Member anawekwa na view, si kwenye form.
    """

    envelope_number = forms.CharField(
        max_length=50,
        label="Envelope Number",
        widget=forms.TextInput(
            attrs={
                "placeholder": "Envelope Number",
            }
        ),
    )

    pledge_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        label="Pledge Amount",
        widget=forms.NumberInput(
            attrs={
                "placeholder": "Amount for this pledge",
                "step": "0.01",
            }
        ),
    )

    pledge_for_construction = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        label="Pledge for Construction",
        widget=forms.NumberInput(
            attrs={
                "placeholder": "Amount for construction (optional)",
                "step": "0.01",
            }
        ),
    )

    year = forms.ModelChoiceField(
        queryset=Year.objects.all(),
        label="Year",
    )

    month = forms.ChoiceField(
        choices=Pledge.MONTH_CHOICES,
        label="Month",
    )

    date_given = forms.DateField(
        label="Date Given",
        widget=forms.DateInput(
            attrs={
                "type": "date",
            }
        ),
    )

    class Meta:
        model = Pledge
        fields = [
            "envelope_number",
            "pledge_amount",
            "pledge_for_construction",
            "year",
            "month",
            "date_given",
        ]

    def __init__(self, *args, **kwargs):
        self.member_instance = kwargs.pop("member", None)
        super().__init__(*args, **kwargs)

        current_year = Year.objects.filter(is_current=True).first()
        if current_year:
            self.fields["year"].initial = current_year

        self.fields["month"].initial = now().strftime("%B")
        self.fields["date_given"].initial = now().date()

    def clean_pledge_for_construction(self):
        value = self.cleaned_data.get("pledge_for_construction")
        if value in ("", None):
            return None
        return value

    def save(self, commit=True):
        pledge = super().save(commit=False)

        if self.member_instance:
            pledge.member = self.member_instance

        if pledge.reduced_amount is None:
            pledge.reduced_amount = 0

        if commit:
            pledge.save()

        return pledge
