"""TimeTemplate.windows: шаблон «Время» — набор окон с типами. Старые шаблоны-интервалы переезжают в наборы
по 60 мин (индивидуальные). Обратно: интервал (start_time/end_time) остаётся охватом набора — ничего не теряется."""
from datetime import time

from django.db import migrations, models

HOUR = 60


def interval_windows(start, end) -> list:
    """Копия на момент миграции (schedule.models.interval_windows может меняться): окна по часу,
    индивидуальные; хвост короче часа отбрасывается, интервал короче часа — одно окно целиком."""
    a, b = start.hour * 60 + start.minute, end.hour * 60 + end.minute
    result = []
    while a + HOUR <= b:
        result.append({"start": f"{a // 60:02d}:{a % 60:02d}", "end": f"{(a + HOUR) // 60:02d}:{(a + HOUR) % 60:02d}",
                       "kind": "individual"})
        a += HOUR
    if not result and b > a:
        result.append({"start": f"{a // 60:02d}:{a % 60:02d}", "end": f"{b // 60:02d}:{b % 60:02d}",
                       "kind": "individual"})
    return result


def forward(apps, schema_editor):
    Template = apps.get_model("schedule", "TimeTemplate")
    for t in Template.objects.all():
        t.windows = interval_windows(t.start_time, t.end_time)
        t.save(update_fields=["windows"])


def backward(apps, schema_editor):
    Template = apps.get_model("schedule", "TimeTemplate")
    for t in Template.objects.exclude(windows=[]):
        t.start_time = time.fromisoformat(min(w["start"] for w in t.windows))
        t.end_time = time.fromisoformat(max(w["end"] for w in t.windows))
        t.save(update_fields=["start_time", "end_time"])


class Migration(migrations.Migration):

    dependencies = [
        ("schedule", "0004_booking_hw_waived"),
    ]

    operations = [
        migrations.AddField(
            model_name="timetemplate",
            name="windows",
            field=models.JSONField(default=list),
        ),
        migrations.AddField(
            model_name="timetemplate",
            name="own",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterModelOptions(
            name="timetemplate",
            options={"ordering": ["start_time", "end_time", "pk"]},
        ),
        migrations.RunPython(forward, backward),
    ]
