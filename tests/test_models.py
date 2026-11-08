from datetime import date, time

import pytest
from django.db import IntegrityError, transaction

from accounts.models import LessonType, User
from homework.models import Homework
from schedule.models import Booking, Slot

D = date(2026, 11, 12)


@pytest.fixture
def slots(db):
    a = Slot.objects.create(date=D, start_time=time(12), end_time=time(13), kind=LessonType.INDIVIDUAL, capacity=1)
    b = Slot.objects.create(date=D, start_time=time(14), end_time=time(15), kind=LessonType.INDIVIDUAL, capacity=1)
    return a, b


def test_user_names(client_user):
    assert client_user.full_name == "Сапарова Айгерим"
    assert client_user.display_name == "Айгерим Сапарова"
    assert client_user.initials == "АС"
    assert client_user.is_client and not client_user.is_coach
    assert client_user.profile.remind_hw_at == "20:00"


def test_create_user_normalizes_phone(db):
    u = User.objects.create_user("8 (701) 555-44-33", "x", first_name="A", last_name="B")
    assert u.phone == "+77015554433"


def test_one_active_booking_per_client_per_day(client_user, slots):
    a, b = slots
    Booking.objects.create(client=client_user, slot=a, date=D)
    with pytest.raises(IntegrityError), transaction.atomic():
        Booking.objects.create(client=client_user, slot=b, date=D)


def test_cancelled_booking_does_not_block_new_one(client_user, slots):
    a, b = slots
    Booking.objects.create(client=client_user, slot=a, date=D, status=Booking.Status.CANCELLED_BY_CLIENT)
    Booking.objects.create(client=client_user, slot=b, date=D)
    assert Booking.objects.filter(client=client_user, date=D).count() == 2


def test_slot_unique_by_date_and_start(slots):
    with pytest.raises(IntegrityError), transaction.atomic():
        Slot.objects.create(date=D, start_time=time(12), end_time=time(13, 30), kind=LessonType.GROUP, capacity=2)


def test_one_homework_per_client_per_day(client_user):
    Homework.objects.create(client=client_user, date=D, drive_file_id="a", duration_sec=60)
    with pytest.raises(IntegrityError), transaction.atomic():
        Homework.objects.create(client=client_user, date=D, drive_file_id="b", duration_sec=60)
