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


def pronoun(user) -> str:
    """«она» / «он» — по тем же правилам рода, что verb."""
    return verb(user, "он", "она")


# Имена на «-ия», у которых дательный на «-ии» (Марии), а не на «-ие» (Алие).
DATIVE_IYA_EXCEPTIONS = {"мария", "лидия", "наталия", "юлия", "виктория", "валерия", "анастасия",
                         "евгения", "ксения", "софия"}
VOWELS = "аеёиоуыэюя"


def dative_name(first_name, female: bool | None = None) -> str:
    """Имя в дательном падеже: «Алия» → «Алие», «Мария» → «Марии», «Анна» → «Анне»,
    «Любовь» → «Любови», «Иван» → «Ивану», «Сергей» → «Сергею». Женские имена на согласную
    не склоняются: «Айгерим» → «Айгерим». Род — аргумент female, а если вместо строки передан
    пользователь — is_female(user) (те же правила, что у verb). Без рода имя на согласную —
    мужское. Непонятное окончание — без изменений."""
    if hasattr(first_name, "first_name"):
        if female is None:
            female = is_female(first_name)
        first_name = first_name.first_name
    name = (first_name or "").strip()
    low = name.lower()
    if not low:
        return name
    if low.endswith("ия"):
        return name[:-1] + ("и" if low in DATIVE_IYA_EXCEPTIONS else "е")
    if low[-1] in "ая":
        return name[:-1] + "е"
    if low == "любовь":
        return name[:-1] + "и"
    if female:
        return name
    if low[-1] == "й":
        return name[:-1] + "ю"
    if low[-1].isalpha() and low[-1] not in VOWELS and low[-1] not in "ьъ":
        return name + "у"
    return name


def accusative_name(first_name, female: bool | None = None) -> str:
    """Имя в винительном падеже: «Тимур» → «Тимура», «Алия» → «Алию», «Мария» → «Марию», «Ольга» → «Ольгу»,
    «Сергей» → «Сергея». Женские имена на согласную и на «ь» не склоняются («Асель», «Любовь»). Род — аргумент
    female, а если вместо строки передан пользователь — is_female(user) (как у dative_name). Без рода имя на
    согласную — мужское. Непонятное окончание — без изменений."""
    if hasattr(first_name, "first_name"):
        if female is None:
            female = is_female(first_name)
        first_name = first_name.first_name
    name = (first_name or "").strip()
    low = name.lower()
    if not low:
        return name
    if low[-1] == "а":
        return name[:-1] + "у"
    if low[-1] == "я":
        return name[:-1] + "ю"
    if female:
        return name
    if low[-1] in "йь":
        return name[:-1] + "я"
    if low[-1].isalpha() and low[-1] not in VOWELS:
        return name + "а"
    return name


def genitive_name(first_name, female: bool | None = None) -> str:
    """Имя в родительном падеже («карточка Ержана», «заметка для Алии»): «Тимур» → «Тимура», «Сергей» → «Сергея»,
    «Алия» → «Алии», «Ольга» → «Ольги», «Анна» → «Анны». Женские имена на согласную и на «ь» не склоняются
    («Асель», «Айгерим»). Род — как у dative_name/accusative_name: аргумент female или is_female(user)."""
    if hasattr(first_name, "first_name"):
        if female is None:
            female = is_female(first_name)
        first_name = first_name.first_name
    name = (first_name or "").strip()
    low = name.lower()
    if not low:
        return name
    if low[-1] == "я" or (low[-1] == "а" and len(low) > 1 and low[-2] in "гкхжшщч"):
        return name[:-1] + "и"
    if low[-1] == "а":
        return name[:-1] + "ы"
    if female:
        return name
    return accusative_name(name, female=False)
