# finance/forms.py

from django import forms
from django.utils.timezone import now

# Models za finance
from .models import (
    Offerings,
    FacilityRenting,
    SpecialContribution,
    DonationItemFund,
    Pledge,
    Category,
    Expenditure,
    OfferingCategory,
    ExpenditureRequest,
)

# Models zingine
from members.models import ChurchMember
from properties.models import ChurchAsset
from settings.models import OutStation, Year


# -----------------------------
# Offerings
# -----------------------------
class OfferingsForm(forms.ModelForm):
    class Meta:
        model = Offerings
        fields = [
            "date_given",
            "service_time",
            "amount",
            "collected_by",
            "recorded_by",
            "mass_name",
            "offering_category",  # 🔴 MUHIMU: imeongezwa hapa
            "notes",
            "outstation",
        ]

        base_style = "border-radius: 50px; padding: 10px;"

        widgets = {
            "date_given": forms.DateInput(
                attrs={
                    "class": "form-control",
                    "type": "date",
                    "value": now().strftime("%Y-%m-%d"),
                    "style": base_style,
                }
            ),
            "service_time": forms.Select(
                attrs={
                    "class": "form-control",
                    "style": base_style,
                }
            ),
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Enter amount collected...",
                    "style": base_style,
                }
            ),
            "mass_name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Enter mass name...",
                    "style": base_style,
                }
            ),
            "offering_category": forms.Select(
                attrs={
                    "class": "form-control",
                    "style": base_style,
                }
            ),
            "notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "placeholder": "Additional notes (optional)...",
                    "rows": 3,
                    "style": "border-radius: 15px; padding: 10px;",
                }
            ),
            "outstation": forms.Select(
                attrs={
                    "class": "form-control",
                    "style": base_style,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # queryset za members & outstations
        self.fields["collected_by"].queryset = ChurchMember.objects.filter(
            status="Active"
        )
        self.fields["recorded_by"].queryset = ChurchMember.objects.filter(
            leader__isnull=False, status="Active"
        )
        self.fields["outstation"].queryset = OutStation.objects.all()

        self.fields["collected_by"].label_from_instance = (
            lambda m: f"✅ {m.full_name}"
        )
        self.fields["recorded_by"].label_from_instance = (
            lambda m: f"✅ {m.full_name}"
        )
        self.fields["outstation"].label_from_instance = (
            lambda o: f"{o.name} - {o.location}"
        )

        # 🔴 offering_category: required + queryset + label
        if "offering_category" in self.fields:
            self.fields["offering_category"].queryset = OfferingCategory.objects.all()
            self.fields["offering_category"].required = True
            self.fields["offering_category"].label = "Offering Category"
            if hasattr(self.fields["offering_category"], "empty_label"):
                self.fields["offering_category"].empty_label = (
                    "— Chagua aina ya sadaka —"
                )

        # ongeza iphone style kwenye selects
        for field_name in ["collected_by", "recorded_by", "outstation", "offering_category"]:
            if field_name in self.fields:
                self.fields[field_name].widget.attrs.update(
                    {
                        "class": "form-control",
                        "style": "border-radius: 50px; padding: 10px;",
                    }
                )


# -----------------------------
# Facility Renting
# -----------------------------
class FacilityRentingForm(forms.ModelForm):
    class Meta:
        model = FacilityRenting
        fields = ["property_rented", "rentor_name", "amount", "date_rented", "end_date", "purpose"]

        base_style = (
            "padding: 14px; border-radius: 15px; border: 1px solid #ccc; "
            "width: 100%; box-sizing: border-box;"
        )

        widgets = {
            "property_rented": forms.Select(
                attrs={
                    "class": "form-control iphone-style",
                    "style": base_style,
                }
            ),
            "rentor_name": forms.TextInput(
                attrs={
                    "class": "form-control iphone-style",
                    "placeholder": "👤 Enter Rentor's Name",
                    "style": base_style,
                }
            ),
            "amount": forms.NumberInput(
                attrs={
                    "class": "form-control iphone-style",
                    "placeholder": "💰 Enter Amount (TZS)",
                    "style": base_style,
                    "min": "0",
                    "step": "0.01",
                }
            ),
            "date_rented": forms.DateInput(
                attrs={
                    "type": "date",
                    "class": "form-control iphone-style",
                    "style": base_style,
                }
            ),
            "end_date": forms.DateInput(
                attrs={
                    "type": "date",
                    "class": "form-control iphone-style",
                    "style": base_style,
                }
            ),
            "purpose": forms.Textarea(
                attrs={
                    "class": "form-control iphone-style",
                    "style": base_style + " height: 100px; resize: none;",
                    "rows": 4,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        allowed_asset_types = ["Building", "Electronics", "Equipment", "Vehicle"]
        self.fields["property_rented"].queryset = ChurchAsset.objects.filter(
            asset_type__in=allowed_asset_types
        )
        self.fields["property_rented"].label = "🏠 Select Property"
        self.fields["rentor_name"].label = "👤 Rentor's Name"
        self.fields["amount"].label = "💰 Amount (TZS)"
        self.fields["date_rented"].label = "📆 Rental Date"
        self.fields["purpose"].label = "🎯 Purpose of Renting"
        self.fields["end_date"].label = "📅 Rental End Date"


# -----------------------------
# Special Contribution
# -----------------------------
class SpecialContributionForm(forms.ModelForm):
    class Meta:
        model = SpecialContribution
        fields = ["contribution_type", "name", "description"]
        base_style = (
            "padding: 14px; border-radius: 15px; border: 1px solid #ccc; "
            "width: 100%; box-sizing: border-box;"
        )
        widgets = {
            "contribution_type": forms.Select(
                attrs={
                    "class": "form-control iphone-style",
                    "style": base_style,
                }
            ),
            "name": forms.TextInput(
                attrs={
                    "class": "form-control iphone-style",
                    "placeholder": "🏷️ Enter Contribution Name",
                    "style": base_style,
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control iphone-style",
                    "placeholder": "📝 Enter Contribution Description",
                    "style": base_style + " height: 100px; resize: none;",
                    "rows": 4,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contribution_type"].label = "Select Contribution Type"
        self.fields["name"].label = "🏷️ Contribution Name"
        self.fields["description"].label = "📝 Description"


# -----------------------------
# Donation Item Fund  (DONOR entry)
# -----------------------------
class DonationItemFundForm(forms.ModelForm):
    """
    Fomu ya kurekodi mchangiaji mmoja:
    - chagua 'member' au weka 'donor_name'
    - weka 'amount', 'date_given', 'note'
    """

    class Meta:
        model = DonationItemFund
        fields = ["member", "donor_name", "amount", "date_given", "note"]
        widgets = {
            "date_given": forms.DateInput(attrs={"type": "date"}),
            "note": forms.Textarea(attrs={"rows": 2}),
        }

    def clean(self):
        cleaned = super().clean()
        member = cleaned.get("member")
        donor_name = (cleaned.get("donor_name") or "").strip()
        amount = cleaned.get("amount")

        if not member and not donor_name:
            raise forms.ValidationError(
                "Weka ‘Member’ au andika ‘Donor name’ (angalau kimoja)."
            )

        if amount is not None and amount < 0:
            self.add_error("amount", "Kiasi hakiwezi kuwa hasi.")

        return cleaned


# -----------------------------
# Pledge
# -----------------------------
class PledgeForm(forms.ModelForm):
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

    member = forms.ModelChoiceField(
        queryset=ChurchMember.objects.filter(status="Active"),
        widget=forms.Select(attrs={"class": "form-control"}),
        help_text="Select the church member making the pledge.",
    )
    year = forms.ModelChoiceField(
        queryset=Year.objects.all(),
        widget=forms.Select(attrs={"class": "form-control"}),
        help_text="The year in which the pledge is being made.",
    )
    month = forms.ChoiceField(
        choices=MONTH_CHOICES,
        widget=forms.Select(attrs={"class": "form-control"}),
        help_text="The month in which the pledge is made.",
    )
    date_given = forms.DateField(
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        help_text="Select the date when the pledge was given.",
    )
    envelope_number = forms.CharField(
        max_length=50,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "📩 Enter Envelope Number",
            }
        ),
        help_text="The envelope number used for the pledge.",
    )
    pledge_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "placeholder": "💰 Enter Pledge Amount",
                "step": "0.01",
            }
        ),
        help_text="Enter the amount pledged.",
    )

    # 🔑 Sio lazima (optional)
    pledge_for_construction = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,  # <-- muhimu: si lazima
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "placeholder": "🏗️ Pledge for Construction (Optional)",
                "step": "0.01",
            }
        ),
        help_text="Optional: leave blank if no construction pledge.",
    )

    class Meta:
        model = Pledge
        fields = [
            "member",
            "year",
            "month",
            "date_given",
            "envelope_number",
            "pledge_amount",
            "pledge_for_construction",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        current_year_obj = Year.objects.filter(is_current=True).first()
        if current_year_obj:
            self.fields["year"].initial = current_year_obj

        self.fields["month"].initial = now().strftime("%B")
        self.fields["date_given"].initial = now().date()

        # ensure only active members appear
        self.fields["member"].queryset = ChurchMember.objects.filter(status="Active")

        # nice label
        self.fields["member"].label_from_instance = (
            lambda obj: f"✅ {obj.full_name} - 📞 {getattr(obj, 'phone_number', '') or 'N/A'} - 🏠 {getattr(obj, 'address', '') or 'N/A'}"
        )

    def clean_pledge_for_construction(self):
        """
        Ruhusu kuachiwa tupu; irudishe None ili iendane na model (null=True, blank=True).
        """
        val = self.cleaned_data.get("pledge_for_construction")
        if val in ("", None):
            return None
        return val


# -----------------------------
# Category
# -----------------------------
class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description"]
        base_style = (
            "padding: 14px; border-radius: 15px; border: 1px solid #ccc; "
            "width: 100%; box-sizing: border-box; font-size: 16px;"
        )
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "placeholder": "Category Name",
                    "style": base_style + " margin-bottom: 10px;",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "placeholder": "Brief description...",
                    "style": base_style + " height: 100px; resize: none;",
                    "rows": 4,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].label = "Category Name"
        self.fields["description"].label = "Description"


# -----------------------------
# Expenditure
# -----------------------------
class ExpenditureForm(forms.ModelForm):
    class Meta:
        model = Expenditure
        fields = [
            "expenditure_purpose",
            "year",
            "month",
            "date_taken",
            "expenditure_amount",
            "receipt",
            "notes",
        ]
        base_style = (
            "padding: 14px; border-radius: 15px; border: 1px solid #ccc; "
            "width: 100%; box-sizing: border-box; font-size: 16px;"
        )
        widgets = {
            "expenditure_purpose": forms.TextInput(
                attrs={
                    "placeholder": "Enter a short purpose for this expenditure",
                    "style": base_style,
                }
            ),
            "year": forms.Select(attrs={"style": base_style}),
            "month": forms.Select(attrs={"style": base_style}),
            "date_taken": forms.DateTimeInput(
                attrs={"type": "datetime-local", "style": base_style}
            ),
            "expenditure_amount": forms.NumberInput(
                attrs={
                    "placeholder": "Enter the expenditure amount",
                    "style": base_style,
                }
            ),
            "receipt": forms.ClearableFileInput(attrs={"style": base_style}),
            "notes": forms.Textarea(
                attrs={
                    "placeholder": "Additional notes or remarks",
                    "rows": 4,
                    "style": base_style + " height: 100px; resize: none;",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            try:
                current_year = Year.objects.get(is_current=True)
                self.fields["year"].initial = current_year
            except Year.DoesNotExist:
                pass
            self.fields["month"].initial = now().strftime("%B")
        self.fields["expenditure_purpose"].label = "Purpose"
        self.fields["year"].label = "Year"
        self.fields["month"].label = "Month"
        self.fields["date_taken"].label = "Date Taken"
        self.fields["expenditure_amount"].label = "Expenditure Amount"
        self.fields["receipt"].label = "Receipt Document"
        self.fields["notes"].label = "Notes"


# -----------------------------
# Offering Category
# -----------------------------
class OfferingCategoryForm(forms.ModelForm):
    class Meta:
        model = OfferingCategory
        fields = ["name", "description"]
        base_style = (
            "padding: 14px; border-radius: 15px; border: 1px solid #ccc; "
            "font-size: 16px; width: 100%; box-sizing: border-box; outline: none;"
        )
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "style": base_style,
                    "placeholder": "Enter category name",
                    "class": "iphone-input",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "style": base_style + " height: 100px; resize: none;",
                    "placeholder": "Optional description...",
                    "class": "iphone-input",
                }
            ),
        }


# -----------------------------
# Finance Chair: Requests & Decisions
# -----------------------------
class ExpenditureRequestForm(forms.ModelForm):
    class Meta:
        model = ExpenditureRequest
        fields = ["purpose", "description", "amount"]
        widgets = {
            "purpose": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Kwa ajili ya ..."}
            ),
            "description": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "amount": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01"}
            ),
        }


class ChairDecisionForm(forms.ModelForm):
    class Meta:
        model = ExpenditureRequest
        fields = ["chair_note"]
        widgets = {
            "chair_note": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Maoni ya mwenyekiti ...",
                }
            )
        }

