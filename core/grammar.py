"""Род глагола: «записался» / «записалась». Поля пола в базе нет — женская фамилия оканчивается на «а»/«я»;
у «нейтральных» фамилий (Лим, Ким, Ли…) род определяется по имени."""

FEMALE_ENDINGS = ("а", "я")


def _ends_female(text) -> bool:
    return (text or "").strip()[-1:].lower() in FEMALE_ENDINGS


def is_female(user) -> bool:
    """True, если фамилия оканчивается на «а»/«я», или фамилия на них не оканчивается (или её нет),
    а имя оканчивается на «а»/«я». Без учёта регистра."""
    return _ends_female(getattr(user, "last_name", "")) or _ends_female(getattr(user, "first_name", ""))


def verb(user, masc: str, fem: str) -> str:
    return fem if is_female(user) else masc
