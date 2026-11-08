from datetime import date, datetime, time, timedelta, timezone as dt_timezone

from core import timeutil


def test_now_local_is_aware_and_in_almaty():
    now = timeutil.now_local()
    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(hours=5)
    utc_now = datetime.now(dt_timezone.utc)
    assert abs((now - utc_now).total_seconds()) < 5


def test_today_follows_patched_now(monkeypatch):
    # 23:30 по Алматы 9 ноября — это ещё 9 ноября, хотя в UTC уже 18:30 того же дня
    fake = timeutil.local_dt(date(2026, 11, 9), time(23, 30))
    monkeypatch.setattr(timeutil, "now_local", lambda: fake)
    assert timeutil.today() == date(2026, 11, 9)


def test_today_after_local_midnight(monkeypatch):
    # 00:10 по Алматы 10 ноября = 19:10 UTC 9 ноября; «сегодня» — 10 ноября
    fake = datetime(2026, 11, 9, 19, 10, tzinfo=dt_timezone.utc)
    monkeypatch.setattr(timeutil, "now_local", lambda: fake.astimezone(timeutil.local_dt(date(2026, 1, 1), time(0)).tzinfo))
    assert timeutil.today() == date(2026, 11, 10)


def test_local_dt_is_aware_plus_five():
    dt = timeutil.local_dt(date(2026, 11, 8), time(23, 59))
    assert dt.tzinfo is not None
    assert dt.utcoffset() == timedelta(hours=5)
    assert dt.astimezone(dt_timezone.utc) == datetime(2026, 11, 8, 18, 59, tzinfo=dt_timezone.utc)
