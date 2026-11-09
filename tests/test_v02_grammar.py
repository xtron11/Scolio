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


@pytest.mark.parametrize("first, last, female", [
    ("Илья", "Петров", False),
    ("Никита", "Сергеев", False),
    ("Савва", "Королёв", False),
    ("Илья", "Пушкин", False),
    ("Никита", "Голицын", False),
    ("Илья", "Боярский", False),
    ("Лука", "Толстой", False),
    ("Илья", "Лукин", False),
    ("Мария", "Петрова", True),
    ("Анна", "Сергеева", True),
    ("Ольга", "Пушкина", True),
    ("Дарья", "Толстая", True),
    ("Мария", "Боярская", True),
    ("Мария", "Лим", True),
    ("Мария", "", True),
])
def test_male_last_name_endings_win_over_first_name(first, last, female):
    assert is_female(SimpleNamespace(first_name=first, last_name=last)) is female
