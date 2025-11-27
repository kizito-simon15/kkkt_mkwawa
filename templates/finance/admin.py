# finance/admin.py

from django.contrib import admin
from django.utils import timezone
from django.utils.safestring import mark_safe

from .models import (
    OfferingCategory, Offerings,
    FacilityRenting,
    SpecialContribution, DonationItemFund,
    Pledge,
    Category, Expenditure,
    ExpenditureRequest, FinanceApprovalLog,
)

# ---------- Helpers ----------

def fmt_money(val):
    try:
        return f"{val:,.2f}"
    except Exception:
        return val

# ---------- Simple admins ----------

@admin.register(OfferingCategory)
class OfferingCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "date_created", "date_updated")
    search_fields = ("name", "description")
    list_per_page = 25
    ordering = ("name",)
    readonly_fields = ("date_created", "date_updated")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "date_created", "date_updated")
    search_fields = ("name", "description")
    list_per_page = 25
    ordering = ("name",)
    readonly_fields = ("date_created", "date_updated")


@admin.register(SpecialContribution)
class SpecialContributionAdmin(admin.ModelAdmin):
    list_display = ("name", "contribution_type", "date_created", "date_updated")
    list_filter = ("contribution_type",)
    search_fields = ("name", "description")
    list_per_page = 25
    ordering = ("-date_created",)
    readonly_fields = ("date_created", "date_updated")


# ---------- Offerings ----------

@admin.register(Offerings)
class OfferingsAdmin(admin.ModelAdmin):
    list_display = (
        "date_given",
        "mass_name",
        "service_time",
        "amount_display",
        "offering_category",
        "outstation",
        "collected_by",
        "recorded_by",
        "year",
        "date_created",
    )
    list_filter = ("service_time", "offering_category", "outstation", "year")
    search_fields = (
        "mass_name",
        "notes",
        "collected_by__full_name",
        "recorded_by__full_name",
        "outstation__name",
    )
    date_hierarchy = "date_given"
    ordering = ("-date_given", "-date_created")
    list_per_page = 50
    raw_id_fields = ("collected_by", "recorded_by", "outstation", "offering_category", "year")
    readonly_fields = ("date_created", "date_updated")

    def amount_display(self, obj):
        return fmt_money(obj.amount)
    amount_display.short_description = "Amount (TZS)"


# ---------- Facility Renting ----------

@admin.register(FacilityRenting)
class FacilityRentingAdmin(admin.ModelAdmin):
    list_display = (
        "receipt_id",
        "property_rented",
        "rentor_name",
        "amount_display",
        "date_rented",
        "end_date",
        "rental_duration",
        "year",
        "date_created",
    )
    list_filter = ("year", "date_rented", "end_date")
    search_fields = ("receipt_id", "rentor_name", "purpose", "property_rented__name")
    date_hierarchy = "date_rented"
    ordering = ("-date_rented", "-date_created")
    list_per_page = 50
    raw_id_fields = ("property_rented", "year")
    readonly_fields = ("receipt_id", "date_created", "date_updated")

    def amount_display(self, obj):
        return fmt_money(obj.amount)
    amount_display.short_description = "Amount (TZS)"


# ---------- Donation Item Fund ----------

# finance/admin.py
from django.contrib import admin
from .models import DonationItemFund

@admin.register(DonationItemFund)
class DonationItemFundAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'contribution',   # SpecialContribution name
        'donor',          # member full_name au donor_name
        'amount_display', # formatted amount
        'date_given',
        'created_at',
    )
    # aina ya mchango (DIOCESAN/JIMBO/FELLOWSHIP) na tarehe
    list_filter = ('contribution_type__contribution_type', 'date_given')
    # epuka ku-refer fields zisizopo; hizi ni salama
    search_fields = ('donor_name', 'note', 'contribution_type__name', 'member__id')
    ordering = ('-date_given', '-id')
    list_per_page = 50
    raw_id_fields = ('contribution_type', 'member')
    readonly_fields = ('created_at',)

    def contribution(self, obj):
        return obj.contribution_type.name
    contribution.admin_order_field = 'contribution_type__name'
    contribution.short_description = 'Contribution'

    def donor(self, obj):
        # onyesha member.full_name kama ipo, vinginevyo __str__, vinginevyo donor_name/—
        if obj.member:
            return getattr(obj.member, 'full_name', str(obj.member))
        return obj.donor_name or '—'
    donor.short_description = 'Donor'

    def amount_display(self, obj):
        return f"{obj.amount:,.2f}"
    amount_display.short_description = 'Amount (TZS)'



# ---------- Pledge ----------

@admin.register(Pledge)
class PledgeAdmin(admin.ModelAdmin):
    list_display = (
        "member",
        "envelope_number",
        "pledge_amount_display",
        "pledge_for_construction_display",
        "year",
        "month",
        "date_given",
        "date_created",
    )
    list_filter = ("year", "month")
    search_fields = ("member__full_name", "envelope_number")
    date_hierarchy = "date_given"
    ordering = ("-date_given", "-date_created")
    list_per_page = 50
    raw_id_fields = ("member", "year")
    readonly_fields = ("date_created", "date_updated")

    def pledge_amount_display(self, obj):
        return fmt_money(obj.pledge_amount)
    pledge_amount_display.short_description = "Pledge Amount"

    def pledge_for_construction_display(self, obj):
        return fmt_money(obj.pledge_for_construction)
    pledge_for_construction_display.short_description = "Construction"


# ---------- Expenditure ----------

@admin.register(Expenditure)
class ExpenditureAdmin(admin.ModelAdmin):
    list_display = (
        "category",
        "expenditure_purpose",
        "month",
        "year",
        "expenditure_amount_display",
        "date_taken",
        "receipt_link",
        "date_created",
    )
    list_filter = ("year", "month", "category")
    search_fields = ("expenditure_purpose", "notes", "category__name")
    date_hierarchy = "date_taken"
    ordering = ("-date_taken", "-date_created")
    list_per_page = 50
    raw_id_fields = ("category", "year")
    readonly_fields = ("date_created", "date_updated")

    def expenditure_amount_display(self, obj):
        return fmt_money(obj.expenditure_amount)
    expenditure_amount_display.short_description = "Amount (TZS)"

    def receipt_link(self, obj):
        if obj.receipt:
            return mark_safe(f'<a href="{obj.receipt.url}" target="_blank">Open</a>')
        return "—"
    receipt_link.short_description = "Receipt"


# ---------- Expenditure Request + Logs ----------

class FinanceApprovalLogInline(admin.TabularInline):
    model = FinanceApprovalLog
    fields = ("action", "actor", "note", "created_at")
    extra = 0
    can_delete = False
    readonly_fields = ("action", "actor", "note", "created_at")
    raw_id_fields = ("actor",)


@admin.register(ExpenditureRequest)
class ExpenditureRequestAdmin(admin.ModelAdmin):
    list_display = (
        "purpose",
        "amount_display",
        "status",
        "requested_by",
        "approved_by",
        "funds_released",
        "created_at",
        "approved_at",
        "funds_released_at",
    )
    list_filter = ("status", "funds_released", "created_at")
    search_fields = ("purpose", "description", "requested_by__username", "approved_by__username")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    list_per_page = 50
    raw_id_fields = ("requested_by", "approved_by")
    readonly_fields = (
        "created_at",
        "updated_at",
        "approved_at",
        "funds_released_at",
    )
    inlines = [FinanceApprovalLogInline]

    actions = ["action_approve", "action_reject", "action_release"]

    # ---- display helpers
    def amount_display(self, obj):
        return fmt_money(obj.amount)
    amount_display.short_description = "Amount (TZS)"

    # ---- actions
    def action_approve(self, request, queryset):
        count = 0
        for obj in queryset:
            if obj.status != ExpenditureRequest.STATUS_APPROVED:
                obj.status = ExpenditureRequest.STATUS_APPROVED
                obj.approved_by = request.user
                obj.approved_at = timezone.now()
                obj.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
                FinanceApprovalLog.objects.create(
                    request=obj,
                    action=FinanceApprovalLog.ACTION_APPROVE,
                    actor=request.user,
                    note=getattr(obj, "chair_note", "") or "Approved via admin action",
                )
                count += 1
        self.message_user(request, f"Approved {count} request(s).")
    action_approve.short_description = "Approve selected requests"

    def action_reject(self, request, queryset):
        count = 0
        for obj in queryset:
            if obj.status != ExpenditureRequest.STATUS_REJECTED:
                obj.status = ExpenditureRequest.STATUS_REJECTED
                obj.approved_by = request.user
                obj.approved_at = timezone.now()
                # ensure there is a note
                if not getattr(obj, "chair_note", ""):
                    obj.chair_note = "Rejected via admin action"
                obj.save(update_fields=["status", "approved_by", "approved_at", "chair_note", "updated_at"])
                FinanceApprovalLog.objects.create(
                    request=obj,
                    action=FinanceApprovalLog.ACTION_REJECT,
                    actor=request.user,
                    note=obj.chair_note,
                )
                count += 1
        self.message_user(request, f"Rejected {count} request(s).")
    action_reject.short_description = "Reject selected requests"

    def action_release(self, request, queryset):
        count = 0
        for obj in queryset:
            if obj.status == ExpenditureRequest.STATUS_APPROVED and not obj.funds_released:
                obj.funds_released = True
                obj.funds_released_at = timezone.now()
                obj.save(update_fields=["funds_released", "funds_released_at", "updated_at"])
                FinanceApprovalLog.objects.create(
                    request=obj,
                    action=FinanceApprovalLog.ACTION_RELEASE,
                    actor=request.user,
                    note="Funds released via admin action",
                )
                count += 1
        self.message_user(request, f"Marked funds released for {count} request(s).")
    action_release.short_description = "Mark funds released (only approved)"

@admin.register(FinanceApprovalLog)
class FinanceApprovalLogAdmin(admin.ModelAdmin):
    list_display = ("request", "action", "actor", "note", "created_at")
    list_filter = ("action", "created_at")
    search_fields = ("request__purpose", "actor__username", "note")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    list_per_page = 50
    raw_id_fields = ("request", "actor")
    readonly_fields = ("created_at",)
