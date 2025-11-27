# finance/migrations/0005_add_pledge_reduction_fields.py
from django.db import migrations, models
from decimal import Decimal

def forwards_fill_remaining(apps, schema_editor):
    Pledge = apps.get_model('finance', 'Pledge')
    for p in Pledge.objects.all():
        total = getattr(p, 'pledge_amount', None) or Decimal("0")
        reduced = getattr(p, 'reduced_amount', None) or Decimal("0")
        remaining = total - reduced
        if remaining < 0:
            remaining = Decimal("0")
        p.reduced_amount = reduced
        p.remaining_amount = remaining
        p.save(update_fields=['reduced_amount', 'remaining_amount'])

class Migration(migrations.Migration):

    dependencies = [
        # tumia migration yako ya mwisho iliyopo tayari; kulingana na ulivyoonyesha ilikuwa 0003_...
        ('finance', '0003_alter_donationitemfund_options_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='pledge',
            name='reduced_amount',
            field=models.DecimalField(max_digits=12, decimal_places=2, default=0),
        ),
        migrations.AddField(
            model_name='pledge',
            name='remaining_amount',
            field=models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True),
        ),
        migrations.RunPython(forwards_fill_remaining, migrations.RunPython.noop),
    ]

