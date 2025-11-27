from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from decimal import Decimal


def backfill_remaining_amount(apps, schema_editor):
    Pledge = apps.get_model('finance', 'Pledge')
    for p in Pledge.objects.all():
        total = p.pledge_amount or Decimal('0')
        reduced = getattr(p, 'reduced_amount', Decimal('0')) or Decimal('0')
        rem = total - reduced
        if rem < 0:
            rem = Decimal('0')
        p.remaining_amount = rem
        p.save(update_fields=['remaining_amount'])


class Migration(migrations.Migration):

    dependencies = [
        ('finance', '0003_alter_donationitemfund_options_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # 1) Ongeza fields kwenye Pledge
        migrations.AddField(
            model_name='pledge',
            name='reduced_amount',
            field=models.DecimalField(default=0, max_digits=12, decimal_places=2),
        ),
        migrations.AddField(
            model_name='pledge',
            name='remaining_amount',
            field=models.DecimalField(null=True, blank=True, max_digits=12, decimal_places=2),
        ),

        # 2) Unda jedwali la historia (hiari lakini inashauriwa)
        migrations.CreateModel(
            name='PledgeReduction',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('amount', models.DecimalField(max_digits=12, decimal_places=2)),
                ('notes', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
                ('pledge', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='reductions', to='finance.pledge')),
            ],
            options={'ordering': ['-created_at']},
        ),

        # 3) Kujaza remaining_amount kwa rekodi zilizopo tayari
        migrations.RunPython(backfill_remaining_amount, migrations.RunPython.noop),
    ]

