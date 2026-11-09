"""Род глагола по фамилии: «записался» / «записалась». Поля пола в базе нет — женская фамилия оканчивается на «а»/«я»."""

FEMALE_ENDINGS = ("а", "я")


def is_female(user) -> bool:
    """True, если фамилия оканчивается на «а»/«я» (без учёта регистра); фамилии нет — по имени."""
    name = (getattr(user, "last_name", "") or "").strip() or (getattr(user, "first_name", "") or "").strip()
    return name[-1:].lower() in FEMALE_ENDINGS


def verb(user, masc: str, fem: str) -> str:
    return fem if is_female(user) else masc
