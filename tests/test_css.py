"""Ремонт F1: app.css — одна система таблеток, цвета только через переменные, кнопки не меньше 44px."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CSS = (ROOT / "static" / "css" / "app.css").read_text(encoding="utf-8")


def _rules(css):
    """[(селектор, тело)] без комментариев; @media разворачивается, @keyframes пропускается."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, i = [], 0
    while True:
        j = css.find("{", i)
        if j < 0:
            return out
        head = css[i:j].strip()
        depth, k = 1, j + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        body = css[j + 1:k - 1]
        if head.startswith("@keyframes"):
            pass
        elif head.startswith("@"):
            out += _rules(body)
        else:
            out.append((head, body))
        i = k


RULES = _rules(CSS)


def _selectors(head):
    return [s.strip() for s in head.split(",")]


def _body_of(selector):
    return " ".join(body for head, body in RULES if selector in _selectors(head))


def test_colors_only_through_variables_outside_root():
    for head, body in RULES:
        if head == ":root":
            continue
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", body), f"цвет без переменной в «{head}»"


def test_pills_are_one_chip_base():
    for old in ("kind-pill", "type-btn", "chip-btn"):
        assert f".{old}" not in CSS
        for path in (ROOT / "templates").rglob("*.html"):
            assert old not in path.read_text(encoding="utf-8"), f"{old} в {path.name}"


def test_segment_selected_state_described_once():
    selected = [head for head, _ in RULES if "segmented" in head
                and ("aria-pressed" in head or "input:checked" in head or "is-active" in head)]
    assert len(selected) == 1, selected


@pytest.mark.parametrize("selector", [
    ".btn", ".btn--sm", ".btn--link", ".chip", ".sort-btn", ".segmented__item", ".segmented--tabs .segmented__item",
    ".ts-link", ".notif__action", ".drive-status__link", ".pick-chip",
])
def test_buttons_are_at_least_tap_size(selector):
    body = _body_of(selector)
    assert "min-height: var(--tap)" in body, selector


def test_icon_buttons_are_tap_size():
    assert "height: var(--tap)" in _body_of(".icon-btn--sm")


def test_no_min_height_below_tap():
    for head, body in RULES:
        for value in re.findall(r"min-height:\s*(\d+)px", body):
            assert int(value) >= 44, f"min-height {value}px в «{head}»"


def test_inline_ts_link_has_vertical_padding():
    body = _body_of(".ts-link")
    padding = re.search(r"padding:\s*([^;]+);", body).group(1).split()
    assert int(padding[0].rstrip("px")) > 0


def _specificity(selector):
    """Грубая специфичность (id, class/attr/pseudo-class, tag); :has() считается по аргументу."""
    sel = re.sub(r"\[[^\]]*\]", ".a", selector)
    has = re.findall(r":has\(([^)]*)\)", sel)
    sel = re.sub(r":has\([^)]*\)", "", sel)
    classes = len(re.findall(r"\.[\w-]+|:(?!:)[\w-]+", sel))
    tags = len(re.findall(r"(?:^|[\s>+~])[a-z][\w-]*", sel))
    extra = max((_specificity(h) for h in has), default=(0, 0, 0))
    return (0, classes + extra[1], tags + extra[2])


@pytest.mark.parametrize("modifier", ["--plain", "--tabs", "--radio"])
def test_selected_segment_outweighs_modifier_item_rule(modifier):
    """Регрессия: выбранный (aria-pressed) пункт не должен перебиваться фоном/цветом модификатора."""
    base = f".segmented{modifier} .segmented__item"
    base_spec = max(_specificity(s) for head, body in RULES for s in _selectors(head)
                    if s == base and re.search(r"background|(?<![-\w])color", body))
    pressed = [s for head, _ in RULES for s in _selectors(head) if 'segmented__item[aria-pressed="true"]' in s]
    assert pressed and min(_specificity(s) for s in pressed) > base_spec, (pressed, base_spec)
