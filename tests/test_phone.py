import pytest

from core.phone import format_phone, normalize_phone, wa_digits


@pytest.mark.parametrize(
    "raw",
    [
        "8 701 234 56 78",
        "+7(701)234-56-78",
        "77012345678",
        "+7 701 234 56 78",
        "87012345678",
        "7012345678",
        " +7 (701) 234 5678 ",
    ],
)
def test_normalize_variants_give_one_login(raw):
    assert normalize_phone(raw) == "+77012345678"


@pytest.mark.parametrize("raw", ["", "abc", "12345", "+1 202 555 0100", "+7 701 234 56 78 9", "9 701 234 56 78", "+7 701 234 56 7x"])
def test_normalize_rejects_garbage(raw):
    with pytest.raises(ValueError):
        normalize_phone(raw)


def test_format_phone():
    assert format_phone("+77012345678") == "+7 701 234 56 78"


def test_wa_digits():
    assert wa_digits("+77012345678") == "77012345678"
