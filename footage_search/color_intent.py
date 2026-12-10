"""Preserve Vietnamese xanh as a color family without merging object evidence."""
from __future__ import annotations

import re

_XANH = re.compile(r"\bxanh(?:\s+(?:nước\s+biển|da\s+trời|dương|biển|lá(?:\s+cây)?|lục|rêu|chuối|ngọc))?\b", re.I)
_EN = re.compile(r"\b(?:blue|green|navy(?: blue)?|azure|teal|cyan|turquoise)(?:\s+or\s+(?:blue|green|navy|azure|teal|cyan|turquoise))*\b", re.I)
_FAMILY = ("blue", "green", "teal", "cyan", "turquoise")
_OBJECT = re.compile(r"\b(?:tay\s+áo|áo\s+khoác|ba\s+lô|áo|quần|mũ|giày|túi|cặp|kính|tóc|cổ|váy|cốc)\b", re.I)


def _object_before(text, color):
    objects = list(_OBJECT.finditer(text[:color.start()]))
    return objects[-1][0].casefold() if objects else None


def color_variants(label, english):
    """Return alternatives for one xanh criterion; None means the ordinary path.

    Explicit Vietnamese qualifiers control the family, even if translation lost
    them. Light/dark and object/relationship qualifiers stay in each alternative.
    Multiple color mentions in one criterion are left for the normal evaluator.
    """
    matches = list(_XANH.finditer(label))
    if len(matches) != 1 or re.search(r"\b(?:không|chẳng|chưa)\b", label, re.I):
        return None
    mention = matches[0]
    color = mention[0].casefold()
    if color == "xanh":
        colors = _FAMILY
    elif color == "xanh ngọc":
        colors = ("teal", "cyan", "turquoise")
    elif re.search(r"lá|lục|rêu|chuối", color):
        colors = ("green",)
    else:
        colors = ("blue",)
    # Never change the colors of two independent objects in a compound label.
    occurrences = list(_EN.finditer(english))
    if len(occurrences) > 1:
        return None
    variants = []
    for name in colors:
        qualified = label[:mention.start()] + ("xanh dương" if name == "blue" else "xanh lá" if name == "green" else "xanh ngọc") + label[mention.end():]
        normalized = _EN.sub(name, english) if occurrences else f"{name} {english}"
        if not re.search(r"\b(?:holding|carrying|wearing|holds|carries|wears)\b", normalized, re.I):
            if re.search(r"\b(?:cầm|xách)\b", label, re.I):
                normalized = "holding " + normalized
            elif re.search(r"\bmang\b", label, re.I):
                normalized = "carrying " + normalized
            elif re.search(r"\b(?:áo|quần|mũ|giày|váy)\b", label, re.I):
                normalized = "wearing " + normalized
        variants.append((qualified, normalized))
    return variants


def normalize_color_criteria(query, criteria):
    mentions = list(_XANH.finditer(query))
    only_generic = bool(mentions) and all(m[0].casefold() == "xanh" for m in mentions)
    result = []
    for label, english in criteria:
        # The parser must not invent a specific shade when every source mention
        # is generic. Mixed generic/specific queries retain their own labels.
        label_mentions = list(_XANH.finditer(label))
        if len(mentions) == len(label_mentions) == 1:
            label = _XANH.sub(lambda _: mentions[0][0], label)
        elif only_generic:
            label = _XANH.sub("xanh", label)
        elif len(label_mentions) == 1:
            obj = _object_before(label, label_mentions[0])
            candidates = [m for m in mentions if obj and _object_before(query, m) == obj]
            if len(candidates) == 1:
                label = _XANH.sub(lambda _: candidates[0][0], label)
        variants = color_variants(label, english)
        if variants:
            names = [next(m[0] for m in _EN.finditer(en)) for _, en in variants]
            english = _EN.sub(" or ".join(names), variants[0][1], count=1)
        result.append((label, english))
    return result
