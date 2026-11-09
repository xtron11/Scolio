"""V02: род глагола — фамилия на «а»/«я», а если фамилия «нейтральная» (Лим, Ким, Ли) — по имени."""
from types import SimpleNamespace

import pytest

from core.grammar import is_female


@pytest.mark.parametrize("first, last, female", [
    ("Мария", "Лим", True),
    ("Светлана", "Ким", True),
    ("Тимур", "Нургалиев", False),
    ("Айгерим", "Сапарова", True),
    ("Дана", "Ли", True),
    ("Ержан", "Ким", False),
])
def test_neutral_last_name_falls_back_to_first_name(first, last, female):
    assert is_female(SimpleNamespace(first_name=first, last_name=last)) is female
