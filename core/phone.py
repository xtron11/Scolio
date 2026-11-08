"""Телефоны: хранение в виде +7XXXXXXXXXX."""
import re

PHONE_ERROR = "Введите номер в формате +7 7XX XXX XX XX"
_ALLOWED = re.compile(r"^[\d\s()+\-]+$")


def normalize_phone(raw: str) -> str:
    """'8 701 …', '+7(701)…', '7701…', '701…' → '+77011234567'; иначе ValueError(PHONE_ERROR)."""
    raw = (raw or "").strip()
    if not raw or not _ALLOWED.match(raw) or raw.count("+") > 1 or ("+" in raw and not raw.startswith("+")):
        raise ValueError(PHONE_ERROR)
    digits = re.sub(r"\D", "", raw)
    if raw.startswith("+"):
        if len(digits) != 11 or digits[0] != "7":
            raise ValueError(PHONE_ERROR)
    elif len(digits) == 11 and digits[0] in "78":
        digits = "7" + digits[1:]
    elif len(digits) == 10:
        digits = "7" + digits
    else:
        raise ValueError(PHONE_ERROR)
    return "+" + digits


def format_phone(p: str) -> str:
    """'+77012345678' → '+7 701 234 56 78'."""
    d = re.sub(r"\D", "", p or "")
    if len(d) != 11:
        return p or ""
    return f"+{d[0]} {d[1:4]} {d[4:7]} {d[7:9]} {d[9:11]}"


def wa_digits(p: str) -> str:
    """'+77012345678' → '77012345678' (для https://wa.me/<цифры>)."""
    return re.sub(r"\D", "", p or "")
