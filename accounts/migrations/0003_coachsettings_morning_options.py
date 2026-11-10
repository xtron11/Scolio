import accounts.models
from django.db import migrations, models


def fill_options(apps, schema_editor):
    """Существующим строкам — варианты по умолчанию; выбранное время, которого нет среди них, — дописывается
    (вытесняя самое старое), чтобы кнопка выбранного времени не пропала."""
    CoachSettings = apps.get_model("accounts", "CoachSettings")
    for cs in CoachSettings.objects.all():
        options = accounts.models.default_morning_options()
        at = cs.morning_summary_at
        if at != "off" and at not in options:
            options = (options + [at])[-3:]
        cs.morning_options = options
        cs.save(update_fields=["morning_options"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_clientprofile_remind_options_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="coachsettings",
            name="morning_options",
            field=models.JSONField(default=accounts.models.default_morning_options,
                                   verbose_name="варианты времени сводки"),
        ),
        migrations.RunPython(fill_options, migrations.RunPython.noop),
    ]
