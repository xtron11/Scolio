import pytest
from django.core.management import CommandError, call_command

from accounts.models import User


def test_createcoach_with_flags(db):
    call_command("createcoach", phone="8 701 555 00 11", first_name="Алия", last_name="Иванова",
                 password="strong-pass-1")
    coach = User.objects.get(phone="+77015550011")
    assert coach.is_coach
    assert coach.display_name == "Алия Иванова"
    assert coach.check_password("strong-pass-1")


def test_createcoach_twice_same_phone_is_clear_error(db):
    call_command("createcoach", phone="+77015550011", first_name="Алия", last_name="Иванова", password="p1-pass")
    with pytest.raises(CommandError, match="уже существует"):
        call_command("createcoach", phone="87015550011", first_name="Другая", last_name="Тренер", password="p2-pass")
    assert User.objects.filter(phone="+77015550011").count() == 1


def test_createcoach_bad_phone(db):
    with pytest.raises(CommandError, match="формате"):
        call_command("createcoach", phone="abc", first_name="A", last_name="B", password="p1-pass")
