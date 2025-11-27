# finance/models.py

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.timezone import now

import random
import string

# External models
from members.models import ChurchMember
from settings.models import Year, OutStation
from properties.models import ChurchAsset


# =========================
#  OFFERING CATEGORY
# =========================
class OfferingCategory(models.Model):
    """
    Offering Category (e.g., Sunday Mass Offering, Fundraising).
    """
    name = models.CharField(
        max_length=255,
        unique=True,
        help_text="Unique name of the offering category (e.g., 'Sunday Mass Offering', 'Fundraising')."
    )
    description = models.TextField(
        blank=True,
        null=True,
        help_text="Additional details or notes about this offering category."
    )
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Offering Category"
        verbose_name_plural = "Offering Categories"

    def __str__(self):
        return self.name


# =========================
#  OFFERINGS
# =========================
class Offerings(models.Model):
    """
    Manage all church offerings.
    """
    SERVICE_TIME_CHOICES = [
        ('Morning', 'Morning'),
        ('Afternoon', 'Afternoon'),
        ('Evening', 'Evening'),
        ('Night', 'Night'),
    ]

    year = models.ForeignKey(
        Year, on_delete=models.PROTECT, null=True, blank=True,
        related_name="offerings",
        help_text="The year in which this offering was recorded."
    )
    date_given = models.DateField(
        default=now,
        help_text="The date offering was given."
    )
    service_time = models.CharField(
        max_length=10, choices=SERVICE_TIME_CHOICES,
        help_text="The service during which the offering was collected."
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    collected_by = models.ForeignKey(
        ChurchMember, on_delete=models.SET_NULL, null=True,
        related_name="offerings_collected",
        help_text="Member who collected the offering."
    )
    recorded_by = models.ForeignKey(
        ChurchMember, on_delete=models.SET_NULL, null=True,
        related_name="offerings_recorded",
        help_text="Member who recorded the offering."
    )
    mass_name = models.CharField(max_length=255, help_text="Name of the mass.")
    notes = models.TextField(blank=True, null=True)
    offering_category = models.ForeignKey(
        OfferingCategory, on_delete=models.CASCADE, related_name="offerings",
        help_text="Category for this offering."
    )
    outstation = models.ForeignKey(
        OutStation, on_delete=models.PROTECT, related_name="offerings",
        help_text="Outstation where this offering was collected."
    )
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        if not self.year:
            current_year = Year.objects.filter(is_current=True).first()
            if current_year:
                self.year = current_year
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.mass_name} - {self.date_given.strftime('%A, %d %B %Y')} - "
            f"{self.service_time} - {self.amount} TZS - {self.outstation.name}"
        )


# =========================
#  FACILITY RENTING
# =========================
class FacilityRenting(models.Model):
    """
    Facility renting details for church assets.
    """
    year = models.ForeignKey(Year, on_delete=models.PROTECT, related_name='facility_rentings')
    property_rented = models.ForeignKey(ChurchAsset, on_delete=models.CASCADE, related_name='facility_rentings')
    rentor_name = models.CharField(max_length=255)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    date_rented = models.DateField(default=now)
    end_date = models.DateField(blank=True, null=True)
    purpose = models.TextField(blank=True, null=True)
    receipt_id = models.CharField(max_length=10, unique=True, editable=False)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_rented']
        verbose_name = "Facility Renting"
        verbose_name_plural = "Facility Rentings"

    def __str__(self):
        return f"Renting: {self.property_rented.name} by {self.rentor_name} - TZS {self.amount:,.2f}"

    def generate_receipt_id(self):
        while True:
            digits = ''.join(random.choices('123456789', k=5))
            letters = ''.join(random.choices(string.ascii_uppercase, k=5))
            combined = list(digits + letters)
            random.shuffle(combined)
            receipt_id = ''.join(combined)
            if not FacilityRenting.objects.filter(receipt_id=receipt_id).exists():
                return receipt_id

    def rental_duration(self):
        if self.end_date:
            delta = self.end_date - self.date_rented
            days = delta.days
            if days < 1:
                return "Less than a day"
            elif days < 7:
                return f"{days} days"
            elif days < 30:
                return f"{days // 7} weeks"
            elif days < 365:
                return f"{days // 30} months"
            return f"{days // 365} years"
        return "N/A"

    def save(self, *args, **kwargs):
        if not self.receipt_id:
            self.receipt_id = self.generate_receipt_id()
        if not self.year_id:
            current_year = Year.objects.filter(is_current=True).first()
            if not current_year:
                raise ValueError("No current year is set in the system.")
            self.year = current_year
        super().save(*args, **kwargs)


# =========================
#  SPECIAL CONTRIBUTION
# =========================
class SpecialContribution(models.Model):
    """
    Special contribution settings (Diocesan / Jimbo / Fellowship).
    """
    CONTRIBUTION_TYPE_CHOICES = [
        ("DIOCESAN", "Special Diocesan contributions"),
        ("JIMBO", "Jimbo contributions"),
        ("FELLOWSHIP", "Fellowship contributions"),
    ]

    contribution_type = models.CharField(
        max_length=20, choices=CONTRIBUTION_TYPE_CHOICES, default="JIMBO",
        help_text="Type of special contribution."
    )
    name = models.CharField(
        max_length=255, unique=True,
        help_text="Name (e.g., Church Renovation Fund, Charity Drive)."
    )
    description = models.TextField(blank=True, null=True)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_created']
        verbose_name = "Special Contribution"
        verbose_name_plural = "Special Contributions"

    def __str__(self):
        return f"{self.get_contribution_type_display()} - {self.name}"


# =========================
#  DONATION ITEM FUND (Donors & Amounts)
# =========================
class DonationItemFund(models.Model):
    """
    Individual donations under a SpecialContribution.
    Supports either a linked Member or a free-text donor_name.
    """
    contribution_type = models.ForeignKey(
        SpecialContribution, on_delete=models.CASCADE,
        related_name='donation_item_funds',
        help_text="The special contribution this donation belongs to."
    )

    year = models.ForeignKey(
        Year, on_delete=models.PROTECT, null=True, blank=True,
        related_name='donation_item_funds',
        help_text="Year of this donation."
    )

    period = models.CharField(max_length=100, blank=True, help_text="e.g., Q1 2025 / January 2025")
    mass_name = models.CharField(max_length=255, blank=True, help_text="Mass/Event name (optional)")

    member = models.ForeignKey(
        ChurchMember, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='contribution_payments',
        help_text="Select a member if the donor is registered."
    )
    donor_name = models.CharField(
        max_length=255, blank=True,
        help_text="If not a member, type the donor's name."
    )

    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    date_given = models.DateField(default=now)
    note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_given', '-id']
        verbose_name = "Donation Item Fund"
        verbose_name_plural = "Donation Item Funds"

    def save(self, *args, **kwargs):
        if not self.year_id:
            current_year = Year.objects.filter(is_current=True).first()
            if current_year:
                self.year = current_year
        super().save(*args, **kwargs)

    def __str__(self):
        who = self.donor_name or (str(self.member) if self.member else "Unknown Donor")
        extra = f" • {self.mass_name}" if self.mass_name else ""
        return f"{who}{extra} - {self.date_given:%d/%m/%Y} ({self.amount})"


# =========================
#  CATEGORY & EXPENDITURE
# =========================
class Category(models.Model):
    """
    Generic finance category for expenditures, etc.
    """
    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, null=True)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Category"
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Expenditure(models.Model):
    """
    Tracks expenditures.
    """
    MONTH_CHOICES = [
        ("January", "January"), ("February", "February"), ("March", "March"),
        ("April", "April"), ("May", "May"), ("June", "June"),
        ("July", "July"), ("August", "August"), ("September", "September"),
        ("October", "October"), ("November", "November"), ("December", "December"),
    ]

    year = models.ForeignKey(Year, on_delete=models.PROTECT, related_name='expenditures')
    month = models.CharField(max_length=15, choices=MONTH_CHOICES)
    date_taken = models.DateTimeField(default=now)
    expenditure_amount = models.DecimalField(max_digits=12, decimal_places=2)
    expenditure_purpose = models.CharField(max_length=255, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    receipt = models.FileField(upload_to="receipt_uploads/", blank=True, null=True)
    date_created = models.DateTimeField(auto_now_add=True)
    date_updated = models.DateTimeField(auto_now=True)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='expenditures')

    class Meta:
        ordering = ['-date_created']
        verbose_name = "Expenditure"
        verbose_name_plural = "Expenditures"

    def __str__(self):
        return f"{self.category.name} - {self.month} {self.year.year}: {self.expenditure_amount}"


# =========================
#  PLEDGE
# =========================
class Pledge(models.Model):
    """
    Financial pledge made by a church member.
    """
    MONTH_CHOICES = [
        ('January', 'January'), ('February', 'February'), ('March', 'March'),
        ('April', 'April'), ('May', 'May'), ('June', 'June'),
        ('July', 'July'), ('August', 'August'), ('September', 'September'),
        ('October', 'October'), ('November', 'November'), ('December', 'December')
    ]

    member = models.ForeignKey(ChurchMember, on_delete=models.CASCADE, related_name="pledges")
    envelope_number = models.CharField(max_length=50)

    # NOTE: nimeacha max_digits=10 ili iendane na migrations zako zilizopo
    pledge_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # 🔁 HAPA NDIYO MABADILIKO: sasa si lazima
    pledge_for_construction = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        default=None
    )

    # Fields za kupunguza na kubaki
    reduced_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    remaining_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    year = models.ForeignKey(Year, on_delete=models.CASCADE, related_name="pledges")
    month = models.CharField(max_length=10, choices=MONTH_CHOICES)
    date_given = models.DateField()

    date_created = models.DateTimeField(default=now, editable=False)
    date_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date_created']

    def __str__(self):
        try:
            return f"{self.member.full_name} - {self.pledge_amount} ({self.year.year}, {self.month})"
        except Exception:
            return f"Pledge #{self.pk}"

    @property
    def member_display(self):
        """Jina + (simu) ikiwa ipo, kwa kuonyesha kwenye jedwali."""
        try:
            phone = f" ({self.member.phone_number})" if getattr(self.member, "phone_number", "") else ""
            return f"{self.member.full_name}{phone}"
        except Exception:
            return str(self.member)

    def save(self, *args, **kwargs):
        """Hakikisha remaining = pledge - reduced kila mara."""
        total = self.pledge_amount or Decimal("0")
        reduced = self.reduced_amount or Decimal("0")
        self.remaining_amount = max(Decimal("0"), total - reduced)
        super().save(*args, **kwargs)


# =========================
#  APPROVAL WORKFLOW
# =========================
User = settings.AUTH_USER_MODEL


class ExpenditureRequest(models.Model):
    STATUS_PENDING = "PENDING"
    STATUS_APPROVED = "APPROVED"
    STATUS_REJECTED = "REJECTED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    purpose = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    requested_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="exp_requests")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)

    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="exp_approvals")
    approved_at = models.DateTimeField(null=True, blank=True)
    chair_note = models.TextField(blank=True)

    funds_released = models.BooleanField(default=False)
    funds_released_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.purpose} - {self.amount} ({self.status})"

    @property
    def can_release(self):
        return self.status == self.STATUS_APPROVED and not self.funds_released


class FinanceApprovalLog(models.Model):
    ACTION_SUBMIT = "SUBMIT"
    ACTION_APPROVE = "APPROVE"
    ACTION_REJECT = "REJECT"
    ACTION_RELEASE = "RELEASE"
    ACTION_CHOICES = [
        (ACTION_SUBMIT, "Submit"),
        (ACTION_APPROVE, "Approve"),
        (ACTION_REJECT, "Reject"),
        (ACTION_RELEASE, "Release Funds"),
    ]

    request = models.ForeignKey(ExpenditureRequest, on_delete=models.CASCADE, related_name="logs")
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.request_id} - {self.action} by {self.actor_id}"

