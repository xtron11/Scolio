"""C01: общие помощники новой клиентской части (дательный падеж, даты, заметки, серия)."""
from datetime import date
from types import SimpleNamespace

import pytest
from django.template import Context, Template

from core.grammar import dative_name, pronoun
from homework.services import note_excerpt
from schedule import dates
from stats.services import streak_caption


@pytest.mark.parametrize("name, expected", [
    ("Алия", "Алие"), ("Мария", "Марии"), ("Юлия", "Юлии"), ("София", "Софии"), ("Анастасия", "Анастасии"),
    ("Анна", "Анне"), ("Ольга", "Ольге"), ("Дарья", "Дарье"), ("Любовь", "Любови"),
    ("Иван", "Ивану"), ("Сергей", "Сергею"),
    ("Кэтрин", "Кэтрину"), ("Лулу", "Лулу"), ("Мэри", "Мэри"), ("", ""),
])
def test_dative_name(name, expected):
    assert dative_name(name) == expected


@pytest.mark.parametrize("name, female, expected", [
    ("Айгерим", True, "Айгерим"), ("Кэтрин", True, "Кэтрин"), ("Алия", True, "Алие"), ("Мария", True, "Марии"),
    ("Любовь", True, "Любови"), ("Иван", False, "Ивану"), ("Сергей", False, "Сергею"), ("Никита", False, "Никите"),
])
def test_dative_name_by_gender(name, female, expected):
    assert dative_name(name, female=female) == expected


@pytest.mark.parametrize("first, last, expected", [
    ("Айгерим", "Сапарова", "Айгерим"), ("Иван", "Петров", "Ивану"),
    ("Тимур", "Ким", "Тимуру"), ("Алия", "Иванова", "Алие"),
])
def test_dative_name_by_user(first, last, expected):
    assert dative_name(SimpleNamespace(first_name=first, last_name=last)) == expected


def test_dative_name_keeps_spaces_trimmed():
    assert dative_name("  Алия ") == "Алие"


@pytest.mark.parametrize("first, last, expected", [
    ("Алия", "Иванова", "она"), ("Иван", "Петров", "он"), ("Алия", "", "она"), ("Тимур", "Ким", "он"),
])
def test_pronoun(first, last, expected):
    assert pronoun(SimpleNamespace(first_name=first, last_name=last)) == expected


@pytest.mark.parametrize("d, expected", [
    (date(2026, 11, 10), "10 нояб"), (date(2026, 1, 3), "3 янв"), (date(2026, 2, 3), "3 февр"),
    (date(2026, 3, 3), "3 марта"), (date(2026, 5, 3), "3 мая"), (date(2026, 6, 3), "3 июня"),
    (date(2026, 7, 3), "3 июля"), (date(2026, 9, 3), "3 сент"), (date(2026, 12, 31), "31 дек"),
])
def test_day_month_short(d, expected):
    assert dates.day_month_short(d) == expected


@pytest.mark.parametrize("d, expected", [
    (date(2026, 11, 9), "в понедельник"), (date(2026, 11, 10), "во вторник"), (date(2026, 11, 11), "в среду"),
    (date(2026, 11, 12), "в четверг"), (date(2026, 11, 13), "в пятницу"), (date(2026, 11, 14), "в субботу"),
    (date(2026, 11, 15), "в воскресенье"),
])
def test_weekday_acc(d, expected):
    assert dates.weekday_acc(d) == expected


def test_dates_span():
    nov = [date(2026, 11, n) for n in (12, 10, 11, 13, 14, 15)]
    assert dates.dates_span(nov) == "10–15 ноября"
    assert dates.dates_span([date(2026, 11, 10), date(2026, 11, 12)]) == "10, 12 ноября"
    assert dates.dates_span([date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2)]) == "30 ноября – 2 декабря"
    assert dates.dates_span([date(2026, 11, 10)]) == "10 ноября"
    assert dates.dates_span([]) == ""


def test_weekday_short_lower_and_month_lower():
    assert dates.weekday_short_lower(date(2026, 11, 11)) == "ср"
    assert dates.month_lower(date(2026, 11, 11)) == "ноябрь"


def test_note_excerpt_strips_stamp_brackets_and_newlines():
    assert note_excerpt("[0:35] Следи за дыханием.\n[1:50] Молодец!") == "0:35 Следи за дыханием. 1:50 Молодец!"


def test_note_excerpt_cuts_by_word():
    note = "Следи за дыханием на подъёме. В остальном всё правильно, молодец! Продолжай в том же темпе дальше"
    text = note_excerpt(note)
    assert text == "Следи за дыханием на подъёме. В остальном всё правильно, молодец! Продолжай в…"
    assert len(text) <= 81
    assert note_excerpt("Одно слово", limit=5) == "Одно…"
    assert note_excerpt("") == ""


@pytest.mark.parametrize("count, best, expected", [
    (6, 8, "Ещё 2 — и новый рекорд"), (7, 7, "Это ваш рекорд!"), (3, 2, "Это ваш рекорд!"),
    (0, 5, "Начните серию сегодня"), (0, 0, "Начните серию сегодня"),
])
def test_streak_caption(count, best, expected):
    assert streak_caption(count, best) == expected


def _render(src, **ctx):
    return Template("{% load homework_tags %}" + src).render(Context(ctx))


def test_note_html_plain_has_stamps_without_brackets():
    html = _render("{{ n|note_html_plain }}", n="[0:35] Дыхание <b>\n[1:50] ок")
    assert '<button type="button" class="ts-link" data-t="35" aria-label="Перемотать на 0:35">0:35</button>' in html
    assert 'data-t="110"' in html and ">1:50</button>" in html
    assert "[0:35]" not in html and "&lt;b&gt;" in html and "<br>" in html


def test_note_html_keeps_brackets():
    assert ">[0:35]</button>" in _render("{{ n|note_html }}", n="[0:35] x")
