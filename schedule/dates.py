"""Русские подписи дат и времени для записи: «Чт, 12 ноября», «чт, 12 ноября, 13:00», «12, 13 ноября»."""
from datetime import date, time

MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря"]
MONTHS_NOM = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
              "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
WEEKDAYS_FULL = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]


def hm(t: time) -> str:
    return f"{t:%H:%M}"


def day_month(d: date) -> str:
    """«12 ноября»."""
    return f"{d.day} {MONTHS_GEN[d.month - 1]}"


def day_short(d: date) -> str:
    """«Чт, 12 ноября»."""
    return f"{WEEKDAYS_SHORT[d.weekday()]}, {day_month(d)}"


def day_full(d: date) -> str:
    """«Четверг, 12 ноября»."""
    return f"{WEEKDAYS_FULL[d.weekday()]}, {day_month(d)}"


def time_range(start: time, end: time) -> str:
    """«12:00–13:00»."""
    return f"{hm(start)}–{hm(end)}"


def minutes_between(start: time, end: time) -> int:
    return (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)


def slot_when(slot) -> str:
    """Для уведомлений: «чт, 12 ноября, 13:00»."""
    return f"{WEEKDAYS_SHORT[slot.date.weekday()].lower()}, {day_month(slot.date)}, {hm(slot.start_time)}"


def dates_list(dates) -> str:
    """[12.11, 13.11] → «12, 13 ноября»; через месяцы — «30 ноября, 1 декабря»."""
    ordered = sorted(set(dates))
    groups: list[tuple[int, int, list[int]]] = []
    for d in ordered:
        if groups and groups[-1][0] == d.year and groups[-1][1] == d.month:
            groups[-1][2].append(d.day)
        else:
            groups.append((d.year, d.month, [d.day]))
    return ", ".join(", ".join(str(n) for n in days) + " " + MONTHS_GEN[m - 1] for _, m, days in groups)


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def windows_count(n: int) -> str:
    """«1 окно», «3 окна», «5 окон»."""
    return f"{n} {plural(n, 'окно', 'окна', 'окон')}"
