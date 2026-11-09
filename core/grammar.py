"""Род глагола: «записался» / «записалась». Поля пола в базе нет — род решает фамилия:
женские окончания (-ова, -ева, -ина, -ая, -ская, вообще «а»/«я») — женский род, мужские
(-ов, -ев, -ёв, -ин, -ын, -ий, -ой, -ский) — мужской. Только у пустой или «нейтральной»
фамилии (Лим, Ким, Ли…) род определяется по имени."""

FEMALE_ENDINGS = ("а", "я")
MALE_LAST_NAME_ENDINGS = ("ов", "ев", "ёв", "ин", "ын", "ий", "ой", "ский")


def _clean(text) -> str:
    return (text or "").strip().lower()


def _ends_female(text) -> bool:
    return _clean(text)[-1:] in FEMALE_ENDINGS


def is_female(user) -> bool:
    """Фамилия на «а»/«я» — True; фамилия с мужским окончанием — False; иначе (фамилии нет
    или она нейтральная) — True, если имя оканчивается на «а»/«я». Без учёта регистра."""
    last = _clean(getattr(user, "last_name", ""))
    if _ends_female(last):
        return True
    if last.endswith(MALE_LAST_NAME_ENDINGS):
        return False
    return _ends_female(getattr(user, "first_name", ""))


def verb(user, masc: str, fem: str) -> str:
    return fem if is_female(user) else masc
