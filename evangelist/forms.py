# evangelist/forms.py
from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from .models import EvangelistReport, ElderDuty
from leaders.models import Leader
from members.models import ChurchMember
from settings.models import Year, OutStation
from finance.models import (
    Pledge,
    Offerings,
    DonationItemFund,
    SpecialContribution,
    OfferingCategory,
)


# =========================
# Shared helpers
# =========================
INPUT_CLS = "form-control"
TEXT_INPUT_STYLE = {
    "class": INPUT_CLS,
}
TEXTAREA_STYLE = {
    "class": INPUT_CLS,
    "rows": 3,
}
SELECT_STYLE = {
    "class": INPUT_CLS,
}
DATE_STYLE = {
    "class": INPUT_CLS,
    "type": "date",
}
NUMBER_STYLE = {
    "class": INPUT_CLS,
    "step": "0.01",
}


MONTH_CHOICES = [
    ("January", "January"),
    ("February", "February"),
    ("March", "March"),
    ("April", "April"),
    ("May", "May"),
    ("June", "June"),
    ("July", "July"),
    ("August", "August"),
    ("September", "September"),
    ("October", "October"),
    ("November", "November"),
    ("December", "December"),
]


def get_current_year():
    return Year.objects.filter(is_current=True).first()


def member_label(member):
    phone = getattr(member, "phone_number", "") or "N/A"
    return f"{member.full_name} - {phone}"


def outstation_label(outstation):
    location = getattr(outstation, "location", "") or "N/A"
    return f"{outstation.name} - {location}"


# =========================
# Evangelist Report
# =========================
class EvangelistReportForm(forms.ModelForm):
    """Main evangelist report form."""

    class Meta:
        model = EvangelistReport
        fields = [
            "date_given",
            "children_count",
            "adults_count",
            "count_10000",
            "count_5000",
            "count_2000",
            "count_1000",
            "count_500",
            "count_200",
            "count_100",
            "count_50",
        ]
        widgets = {
            "date_given": forms.DateInput(attrs=DATE_STYLE),
            "children_count": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "Children count"}
            ),
            "adults_count": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "Adults count"}
            ),
            "count_10000": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "10,000 notes"}
            ),
            "count_5000": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "5,000 notes"}
            ),
            "count_2000": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "2,000 notes"}
            ),
            "count_1000": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "1,000 notes"}
            ),
            "count_500": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "500 coins"}
            ),
            "count_200": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "200 coins"}
            ),
            "count_100": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "100 coins"}
            ),
            "count_50": forms.NumberInput(
                attrs={**NUMBER_STYLE, "placeholder": "50 coins"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if not self.instance.pk:
            self.fields["date_given"].initial = timezone.localdate()

        self.fields["date_given"].label = "Date Given"
        self.fields["children_count"].label = "Children"
        self.fields["adults_count"].label = "Adults"

    def clean(self):
        cleaned = super().clean()

        numeric_fields = [
            "children_count",
            "adults_count",
            "count_10000",
            "count_5000",
            "count_2000",
            "count_1000",
            "count_500",
            "count_200",
            "count_100",
            "count_50",
        ]

        for field in numeric_fields:
            value = cleaned.get(field)
            if value is not None and value < 0:
                self.add_error(field, "Value cannot be negative.")

        return cleaned


class ElderDutyForm(forms.ModelForm):
    """Single elder-on-duty row."""

    elder = forms.ModelChoiceField(
        queryset=Leader.objects.filter(occupation="Elder"),
        label="Elder on duty",
        widget=forms.Select(attrs=SELECT_STYLE),
    )

    class Meta:
        model = ElderDuty
        fields = ["elder"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["elder"].empty_label = "Select elder"


ElderDutyFormSet = inlineformset_factory(
    parent_model=EvangelistReport,
    model=ElderDuty,
    form=ElderDutyForm,
    extra=1,
    can_delete=False,
)


# =========================
# Evangelist -> Finance : Pledge
# =========================
class EvangelistPledgeForm(forms.ModelForm):
    member = forms.ModelChoiceField(
        queryset=ChurchMember.objects.filter(status="Active"),
        widget=forms.Select(attrs=SELECT_STYLE),
        help_text="Select the member making the pledge.",
    )

    month = forms.ChoiceField(
        choices=MONTH_CHOICES,
        widget=forms.Select(attrs=SELECT_STYLE),
    )

    date_given = forms.DateField(
        widget=forms.DateInput(attrs=DATE_STYLE),
    )

    envelope_number = forms.CharField(
        max_length=50,
        widget=forms.TextInput(
            attrs={**TEXT_INPUT_STYLE, "placeholder": "Enter envelope number"}
        ),
    )

    pledge_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={**NUMBER_STYLE, "placeholder": "Enter pledge amount"}
        ),
    )

    pledge_for_construction = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(
            attrs={**NUMBER_STYLE, "placeholder": "Optional construction amount"}
        ),
    )

    class Meta:
        model = Pledge
        fields = [
            "member",
            "envelope_number",
            "pledge_amount",
            "pledge_for_construction",
            "month",
            "date_given",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["member"].label_from_instance = member_label
        self.fields["month"].initial = timezone.localdate().strftime("%B")
        self.fields["date_given"].initial = timezone.localdate()

    def clean_pledge_for_construction(self):
        value = self.cleaned_data.get("pledge_for_construction")
        if value in ("", None):
            return None
        if value < 0:
            raise forms.ValidationError("Construction amount cannot be negative.")
        return value

    def clean_pledge_amount(self):
        value = self.cleaned_data.get("pledge_amount")
        if value is not None and value < 0:
            raise forms.ValidationError("Pledge amount cannot be negative.")
        return value


# =========================
# Evangelist -> Finance : Offering
# =========================
class EvangelistOfferingForm(forms.ModelForm):
    collected_by = forms.ModelChoiceField(
        queryset=ChurchMember.objects.filter(status="Active"),
        widget=forms.Select(attrs=SELECT_STYLE),
        help_text="Member who collected the offering.",
    )

    date_given = forms.DateField(
        widget=forms.DateInput(attrs=DATE_STYLE),
        required=False,
    )

    service_time = forms.ChoiceField(
        choices=Offerings.SERVICE_TIME_CHOICES,
        widget=forms.Select(attrs=SELECT_STYLE),
    )

    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={**NUMBER_STYLE, "placeholder": "Enter offering amount"}
        ),
    )

    mass_name = forms.CharField(
        widget=forms.TextInput(
            attrs={**TEXT_INPUT_STYLE, "placeholder": "Enter mass/service name"}
        ),
    )

    offering_category = forms.ModelChoiceField(
        queryset=OfferingCategory.objects.all(),
        widget=forms.Select(attrs=SELECT_STYLE),
        help_text="Select offering category.",
    )

    outstation = forms.ModelChoiceField(
        queryset=OutStation.objects.all(),
        widget=forms.Select(attrs=SELECT_STYLE),
        help_text="Select outstation.",
    )

    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={**TEXTAREA_STYLE, "placeholder": "Optional notes"}
        ),
    )

    class Meta:
        model = Offerings
        fields = [
            "date_given",
            "service_time",
            "amount",
            "collected_by",
            "mass_name",
            "offering_category",
            "notes",
            "outstation",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["collected_by"].label_from_instance = member_label
        self.fields["outstation"].label_from_instance = outstation_label
        self.fields["date_given"].initial = timezone.localdate()

    def clean_amount(self):
        value = self.cleaned_data.get("amount")
        if value is not None and value < 0:
            raise forms.ValidationError("Amount cannot be negative.")
        return value


# =========================
# Evangelist -> Finance : Special Contribution
# =========================
class EvangelistSpecialContributionForm(forms.ModelForm):
    contribution_type = forms.ModelChoiceField(
        queryset=SpecialContribution.objects.all(),
        widget=forms.Select(attrs=SELECT_STYLE),
        help_text="Select the special contribution type.",
    )

    member = forms.ModelChoiceField(
        queryset=ChurchMember.objects.filter(status="Active"),
        required=False,
        widget=forms.Select(attrs=SELECT_STYLE),
        help_text="Choose member if donor is registered.",
    )

    donor_name = forms.CharField(
        required=False,
        widget=forms.TextInput(
            attrs={**TEXT_INPUT_STYLE, "placeholder": "Or enter donor name"}
        ),
    )

    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={**NUMBER_STYLE, "placeholder": "Enter amount"}
        ),
    )

    date_given = forms.DateField(
        widget=forms.DateInput(attrs=DATE_STYLE),
        required=False,
    )

    note = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={**TEXTAREA_STYLE, "placeholder": "Optional notes"}
        ),
    )

    class Meta:
        model = DonationItemFund
        fields = [
            "contribution_type",
            "member",
            "donor_name",
            "amount",
            "date_given",
            "note",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["member"].label_from_instance = member_label
        self.fields["date_given"].initial = timezone.localdate()
        self.fields["contribution_type"].empty_label = "Select contribution type"

    def clean(self):
        cleaned = super().clean()

        member = cleaned.get("member")
        donor_name = (cleaned.get("donor_name") or "").strip()
        amount = cleaned.get("amount")

        if not member and not donor_name:
            raise forms.ValidationError(
                "Choose a member or enter donor name."
            )

        if amount is not None and amount < 0:
            self.add_error("amount", "Amount cannot be negative.")

        return cleaned
