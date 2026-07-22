from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("companies", "0005_alter_companyuser_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="company",
            name="minimum_order_total",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0.00"),
                help_text="Minimum payable total required to place an order with this company. 0 means no minimum.",
                max_digits=12,
            ),
        ),
    ]
