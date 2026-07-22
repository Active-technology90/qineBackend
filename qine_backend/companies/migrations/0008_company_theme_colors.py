from django.db import migrations, models
import django.core.validators


class Migration(migrations.Migration):

    dependencies = [
        ("companies", "0007_company_delivery_fee_per_km_company_latitude_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="company",
            name="theme_primary",
            field=models.CharField(
                default="#674FA3",
                help_text="Dashboard primary brand color in #RRGGBB format",
                max_length=7,
                validators=[
                    django.core.validators.RegexValidator(
                        message="Enter a valid hex color in #RRGGBB format.",
                        regex="^#[0-9A-Fa-f]{6}$",
                    )
                ],
            ),
        ),
        migrations.AddField(
            model_name="company",
            name="theme_dark",
            field=models.CharField(
                default="#6750A4",
                help_text="Dashboard dark brand color in #RRGGBB format",
                max_length=7,
                validators=[
                    django.core.validators.RegexValidator(
                        message="Enter a valid hex color in #RRGGBB format.",
                        regex="^#[0-9A-Fa-f]{6}$",
                    )
                ],
            ),
        ),
        migrations.AddField(
            model_name="company",
            name="theme_light",
            field=models.CharField(
                default="#8B6BB5",
                help_text="Dashboard light brand color in #RRGGBB format",
                max_length=7,
                validators=[
                    django.core.validators.RegexValidator(
                        message="Enter a valid hex color in #RRGGBB format.",
                        regex="^#[0-9A-Fa-f]{6}$",
                    )
                ],
            ),
        ),
    ]
