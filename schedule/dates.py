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


def day_when(d: date) -> str:
    """«пт, 13 ноября» — для строк ленты и заголовков «Уже создано · …»."""
    return f"{WEEKDAYS_SHORT[d.weekday()].lower()}, {day_month(d)}"


def length(minutes: int) -> str:
    """Длительность окна: «45 мин», «1 ч», «1 ч 45 мин»."""
    hours, rest = divmod(max(minutes, 0), 60)
    if not hours:
        return f"{rest} мин"
    return f"{hours} ч {rest} мин" if rest else f"{hours} ч"


def schedule_title(d: date, today: date) -> str:
    """Заголовок дня в расписании: «Сегодня, понедельник 9 ноября» / «Среда, 11 ноября»."""
    if d == today:
        return f"Сегодня, {WEEKDAYS_FULL[d.weekday()].lower()} {day_month(d)}"
    return day_full(d)


MONTHS_SHORT = ["янв", "февр", "марта", "апр", "мая", "июня", "июля", "авг", "сент", "окт", "нояб", "дек"]
WEEKDAYS_ACC = ["в понедельник", "во вторник", "в среду", "в четверг", "в пятницу", "в субботу", "в воскресенье"]


def day_month_short(d: date) -> str:
    """«10 нояб»."""
    return f"{d.day} {MONTHS_SHORT[d.month - 1]}"


def weekday_acc(d: date) -> str:
    """«во вторник», «в среду»."""
    return WEEKDAYS_ACC[d.weekday()]


def weekday_short_lower(d: date) -> str:
    """«ср»."""
    return WEEKDAYS_SHORT[d.weekday()].lower()


def month_lower(d: date) -> str:
    """«ноябрь»."""
    return MONTHS_NOM[d.month - 1].lower()


def dates_span(dates) -> str:
    """Даты подряд — диапазон: «10–15 ноября», «30 ноября – 2 декабря»; иначе списком: «10, 12 ноября»."""
    ordered = sorted(set(dates))
    if not ordered:
        return ""
    if len(ordered) == 1 or (ordered[-1] - ordered[0]).days != len(ordered) - 1:
        return dates_list(ordered)
    first, last = ordered[0], ordered[-1]
    if (first.year, first.month) == (last.year, last.month):
        return f"{first.day}–{last.day} {MONTHS_GEN[last.month - 1]}"
    return f"{day_month(first)} – {day_month(last)}"
