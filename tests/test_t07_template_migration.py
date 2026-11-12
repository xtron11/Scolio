"""T07: миграция TimeTemplate.windows — старые шаблоны-интервалы становятся наборами окон по 60 мин (индивид.)."""
import importlib
from datetime import time

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

BEFORE = [("schedule", "0004_booking_hw_waived")]
AFTER = [("schedule", "0005_timetemplate_windows")]

migration = importlib.import_module("schedule.migrations.0005_timetemplate_windows")


def ind(start, end):
    return {"start": start, "end": end, "kind": "individual"}


def test_interval_to_windows_by_hour():
    assert migration.interval_windows(time(12), time(16)) == [
        ind("12:00", "13:00"), ind("13:00", "14:00"), ind("14:00", "15:00"), ind("15:00", "16:00")]
    # хвост короче часа отбрасывается, как в старой нарезке «1 час»
    assert migration.interval_windows(time(9, 30), time(12)) == [ind("09:30", "10:30"), ind("10:30", "11:30")]
    # интервал короче часа — одно окно на весь интервал, данные не пропадают
    assert migration.interval_windows(time(17), time(17, 45)) == [ind("17:00", "17:45")]


def _migrate(target):
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    return executor.loader.project_state(target).apps


@pytest.mark.django_db(transaction=True)
def test_migration_moves_intervals_and_reverses():
    try:
        apps = _migrate(BEFORE)
        User = apps.get_model("accounts", "User")
        Template = apps.get_model("schedule", "TimeTemplate")
        coach = User.objects.create(phone="+77019990000", role="coach", first_name="Алия")
        Template.objects.create(coach=coach, start_time=time(12), end_time=time(16))
        Template.objects.create(coach=coach, start_time=time(10), end_time=time(12))

        apps = _migrate(AFTER)
        rows = {(t.start_time, t.end_time): t for t in apps.get_model("schedule", "TimeTemplate").objects.all()}
        assert rows[(time(12), time(16))].windows == [
            ind("12:00", "13:00"), ind("13:00", "14:00"), ind("14:00", "15:00"), ind("15:00", "16:00")]
        assert rows[(time(10), time(12))].windows == [ind("10:00", "11:00"), ind("11:00", "12:00")]
        assert not any(t.own for t in rows.values())  # перенесённые — не «своё»

        apps = _migrate(BEFORE)  # обратно: интервалы на месте
        back = apps.get_model("schedule", "TimeTemplate").objects.order_by("start_time")
        assert [(t.start_time, t.end_time) for t in back] == [(time(10), time(12)), (time(12), time(16))]
    finally:
        _migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
