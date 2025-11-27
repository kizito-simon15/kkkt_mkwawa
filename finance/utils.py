# finance/utils.py
import json

from django.db import models
from django.db.models import Sum, Q
from django.utils.timezone import now

from .models import Offerings, DonationItemFund, FacilityRenting


def get_offerings_data():
    """
    Fetches total offerings per date for the current year and returns JSON data
    for visualization with JavaScript.
    """
    current_year = now().year

    offerings_data = (
        Offerings.objects
        .filter(date_given__year=current_year)
        .values('date_given')
        .annotate(total_amount=models.Sum('amount'))
        .order_by('date_given')
    )

    if not offerings_data:
        return json.dumps({
            "labels": [],
            "data": [],
            "highest_date": None,
            "lowest_date": None,
            "analysis": "No offerings data available for the current year."
        })

    offerings_list = list(offerings_data)

    labels = [item['date_given'].strftime('%Y-%m-%d') for item in offerings_list]
    data = [float(item['total_amount']) for item in offerings_list]

    highest_index = data.index(max(data))
    lowest_index = data.index(min(data))

    highest_date = labels[highest_index]
    highest_amount = data[highest_index]

    lowest_date = labels[lowest_index]
    lowest_amount = data[lowest_index]

    analysis = (
        f"The highest offering was on **{highest_date}**, with a total amount of **TZS {highest_amount:,.2f}**. "
        f"The lowest offering was on **{lowest_date}**, with **TZS {lowest_amount:,.2f}**. "
        f"This analysis helps track offering trends and financial growth in the church."
    )

    return json.dumps({
        "labels": labels,
        "data": data,
        "highest_date": highest_date,
        "lowest_date": lowest_date,
        "analysis": analysis
    })


def get_special_contributions_data():
    """
    Fetches total funds per Special Contribution for the current year and
    returns JSON data for visualization with Chart.js.
    """
    # Use Year.is_current=True per your models
    item_funds = DonationItemFund.objects.filter(year__is_current=True)

    if not item_funds.exists():
        return json.dumps({
            "labels": [],
            "data": [],
            "highest_contribution": None,
            "lowest_contribution": None,
            "analysis": "No Special Contributions data available for the current year."
        })

    grouped_data = (
        item_funds
        .values('contribution_type__name')
        .annotate(total_amount=Sum('amount'))
        .order_by('-total_amount')
    )

    grouped_list = list(grouped_data)

    labels = [item['contribution_type__name'] for item in grouped_list]
    data = [float(item['total_amount']) for item in grouped_list]

    highest_index = data.index(max(data))
    lowest_index = data.index(min(data))

    highest_contribution = labels[highest_index]
    highest_amount = data[highest_index]
    lowest_contribution = labels[lowest_index]
    lowest_amount = data[lowest_index]

    analysis = (
        f"The highest special contribution is **{highest_contribution}** at "
        f"**TZS {highest_amount:,.2f}**, while the lowest is **{lowest_contribution}** with "
        f"**TZS {lowest_amount:,.2f}**. This helps the church understand the distribution of special contributions."
    )

    return json.dumps({
        "labels": labels,
        "data": data,
        "highest_contribution": highest_contribution,
        "lowest_contribution": lowest_contribution,
        "analysis": analysis
    })


def get_asset_finance_data():
    """
    Retrieves total financial data for each church asset in the current year.
    Returns JSON data for frontend visualization.
    """
    # Filtering by Year.is_current=True as per your FacilityRenting model
    assets_data = (
        FacilityRenting.objects
        .filter(year__is_current=True)
        .values('property_rented__name')
        .annotate(total_income=models.Sum('amount'))
    )

    if not assets_data:
        return json.dumps({
            "labels": [],
            "data": [],
            "highest_asset": None,
            "lowest_asset": None,
            "analysis": "No asset financial data available for the current year."
        })

    asset_finance = list(assets_data)

    labels = [item['property_rented__name'] for item in asset_finance]
    data = [float(item['total_income']) for item in asset_finance]

    highest_asset_index = data.index(max(data))
    lowest_asset_index = data.index(min(data))

    highest_asset = labels[highest_asset_index]
    highest_income = data[highest_asset_index]
    lowest_asset = labels[lowest_asset_index]
    lowest_income = data[lowest_asset_index]

    analysis = (
        f"The asset with the highest financial contribution is **{highest_asset}** with **TZS {highest_income:,.2f}**. "
        f"The asset with the lowest financial contribution is **{lowest_asset}** with **TZS {lowest_income:,.2f}**. "
        f"This analysis helps in decision-making regarding property utilization and rental strategy."
    )

    return json.dumps({
        "labels": labels,
        "data": data,
        "highest_asset": highest_asset,
        "lowest_asset": lowest_asset,
        "analysis": analysis
    })


def notify_roles(title, message):
    """
    Tuma Notification kwa Finance + Mchungaji.
    Rekebisha selectors kulingana na models zako kama vina majina tofauti.
    """
    try:
        from notifications.models import Notification
        from members.models import ChurchMember
    except Exception:
        # Kama huna apps hizi, ruka kimyakimya bila kuvunja app yako
        return

    recipients = ChurchMember.objects.filter(
        Q(leader__occupation__icontains="Treasurer") |
        Q(leader__occupation__icontains="Accountant") |
        Q(leader__occupation__icontains="Finance") |
        Q(leader__occupation__icontains="Chair") |
        Q(leader__occupation__icontains="Pastor")
    ).distinct()

    for m in recipients:
        Notification.objects.create(title=title, message=message, church_member=m)
