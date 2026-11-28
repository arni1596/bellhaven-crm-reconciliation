"""Address, name, phone, and money normalization used by matching and the CHOW rule."""

from __future__ import annotations

import math
import re
from difflib import SequenceMatcher

_DIRECTIONS = {
    "north": "n",
    "south": "s",
    "east": "e",
    "west": "w",
    "northeast": "ne",
    "northwest": "nw",
    "southeast": "se",
    "southwest": "sw",
    "n": "n",
    "s": "s",
    "e": "e",
    "w": "w",
    "ne": "ne",
    "nw": "nw",
    "se": "se",
    "sw": "sw",
}
_SUFFIXES = {
    "street": "st",
    "st": "st",
    "avenue": "ave",
    "ave": "ave",
    "road": "rd",
    "rd": "rd",
    "drive": "dr",
    "dr": "dr",
    "boulevard": "blvd",
    "blvd": "blvd",
    "lane": "ln",
    "ln": "ln",
    "court": "ct",
    "ct": "ct",
    "place": "pl",
    "pl": "pl",
    "parkway": "pkwy",
    "pkwy": "pkwy",
    "highway": "hwy",
    "hwy": "hwy",
    "circle": "cir",
    "cir": "cir",
    "pike": "pike",
    "pk": "pike",
    "terrace": "ter",
    "ter": "ter",
}
_GENERIC_NAME_TOKENS = {
    "the",
    "of",
    "at",
    "and",
    "a",
    "bellhaven",
    "senior",
    "living",
    "care",
    "center",
    "health",
    "healthcare",
    "nursing",
    "rehabilitation",
    "rehab",
    "community",
    "communities",
    "gardens",
    "manor",
    "assisted",
    "memory",
    "support",
    "home",
    "retirement",
    "facility",
    "campus",
    "commons",
    "village",
    "place",
    "house",
}


def display_name(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def loose_name(value: str | None) -> str:
    text = (value or "").lower().replace("&", " and ").replace("-", " ")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    tokens = []
    for token in text.split():
        if token == "centre":
            token = "center"
        tokens.append(token)
    text = " ".join(tokens).replace("healthcare", "health care")
    text = re.sub(r"\s+", " ", text).strip()
    if text.startswith("the "):
        text = text[4:]
    return text


def names_equal(left: str | None, right: str | None) -> bool:
    return loose_name(left) == loose_name(right) and loose_name(left) != ""


def name_ratio(left: str | None, right: str | None) -> float:
    a, b = loose_name(left), loose_name(right)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def distinctive_tokens(value: str | None) -> set[str]:
    return {
        token
        for token in loose_name(value).split()
        if token not in _GENERIC_NAME_TOKENS and len(token) >= 5
    }


def norm_street(value: str | None) -> str:
    text = (value or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    raw = text.split()
    if len(raw) >= 3 and raw[0] == "p" and raw[1] == "o" and raw[2] == "box":
        raw = ["po", "box", *raw[3:]]
    if len(raw) >= 2 and raw[0] == "po" and raw[1] == "box":
        return " ".join(["po", "box", *raw[2:]])
    out = []
    for token in raw:
        if token in _DIRECTIONS:
            out.append(_DIRECTIONS[token])
        elif token in _SUFFIXES:
            out.append(_SUFFIXES[token])
        else:
            out.append(token)
    return " ".join(out)


def is_po_box(value: str | None) -> bool:
    return norm_street(value).startswith("po box")


def address_key(street: str | None, city: str | None, state: str | None) -> str:
    return "|".join(
        [
            norm_street(street),
            (city or "").strip().lower(),
            (state or "").strip().lower(),
        ]
    )


def zip5(value: str | None) -> str:
    digits = re.sub(r"\D", "", value or "")
    return digits[:5]


def phone_digits(value: str | None) -> str:
    return re.sub(r"\D", "", value or "")


def blank(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def money(value) -> float | None:
    """Return a number, 0 for blank, or None when the value cannot be read.

    None means the billing figure is unknown. Callers preserve the account
    rather than treating unknown money as zero.
    """
    if value is None:
        return 0.0
    if isinstance(value, str):
        if not value.strip():
            return 0.0
        value = value.strip().replace(",", "").replace("$", "")
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def requires_chow(lifetime_revenue, outstanding_ar) -> bool:
    """True when an ownership move must preserve the original account.

    Both lifetime revenue and outstanding AR must be greater than zero.
    Zero on either side allows a direct re-parent. Unreadable amounts do not
    count as zero.
    """
    revenue = money(lifetime_revenue)
    ar = money(outstanding_ar)
    if revenue is None or ar is None:
        return True
    return revenue > 0 and ar > 0


def same_money(left, right) -> bool:
    a, b = money(left), money(right)
    if a is None or b is None:
        return blank(left) == blank(right)
    return abs(a - b) < 1e-9


_CARE_MAP = {
    "assisted living": "Assisted Living",
    "memory support": "Memory Care",
    "memory care": "Memory Care",
    "short-term rehabilitation & nursing": "Skilled Nursing",
    "short-term rehabilitation and nursing": "Skilled Nursing",
    "skilled nursing": "Skilled Nursing",
    "independent living": "Independent Living",
}


def map_care_type(offerings: list[str] | tuple[str, ...]) -> str:
    mapped = []
    for offering in offerings:
        key = re.sub(r"\s+", " ", offering.strip().lower())
        mapped.append(_CARE_MAP.get(key, offering.strip()))
    # Keep order, drop empties and duplicates.
    seen = []
    for item in mapped:
        if item and item not in seen:
            seen.append(item)
    return "; ".join(seen)
