"""Conservative bag and carrying intent shared by retrieval and verification."""

from __future__ import annotations

import re


_BAG_TYPES = {
    "backpack": {"backpack", "rucksack"},
    "schoolbag": {"schoolbag", "school bag", "backpack", "rucksack"},
    "briefcase": {"briefcase"},
    "bag": {"bag", "tote", "duffel", "shoulder bag"},
}
_EXCLUDED = {"paper bag", "plastic bag", "shopping bag", "suitcase", "luggage"}
_BROAD_TYPES = set().union(*_BAG_TYPES.values())
_HAND = re.compile(r"\b(?:hand|hands|handheld|grip|gripping|handle|handles|in (?:his|her|their) hand)\b", re.I)
_STRAP = re.compile(r"\b(?:strap|straps|shoulder|worn|wearing|slung)\b", re.I)
_BACK_LOCATION = re.compile(r"\b(?:on|over|across) (?:his |her |their |the )?back\b", re.I)
_COLORS = {"black", "white", "blue", "red", "green", "gray", "grey", "yellow", "pink", "brown", "beige", "orange", "purple", "dark", "light", "tan"}
_QUERY_FILLER = {"a", "an", "the", "person", "is", "with", "in", "on", "over", "their", "his", "her", "hand", "hands", "carrying", "carry", "holds", "holding", "hold", "wearing", "wear", "worn", "bag", "backpack", "rucksack", "briefcase", "schoolbag", "school", "tote", "duffel", "shoulder", "strap", "straps", "handle", "handles", "back", "pair", "pairs"}
_ADJUNCT = re.compile(r"\b(?:with|featuring|including)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:or (?:an? )?(?:item|object|thing)|possibly|maybe|unclear|ambiguous|bag[- ]like|looks? like|appears? to be|not|no|without|absent|hidden|occluded|obscured)\b", re.I)
_BAG_MENTION = re.compile(
    r"(?:(?P<verb>mang|xách|cầm|đeo)\s+)?"
    r"(?P<object>cặp\s+tài\s+liệu|cặp\s+công\s+văn|cặp\s+sách|ba\s*lô|balo|cặp(?:\s+kính)?)"
    r"(?:\s+(?P<postverb>xách|cầm|mang|đeo))?(?:\s+(?P<location>sau\s+lưng))?",
    re.I,
)


def preserve_bag_query_actions(query: str, criteria: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Restore the user's Vietnamese carrying verb after the model extracts labels."""
    mentions = list(_BAG_MENTION.finditer(query))
    if not mentions:
        return criteria
    used: set[int] = set()
    normalized = []
    for label, english in criteria:
        intent = bag_intent(label, english)
        if intent is None:
            normalized.append((label, english))
            continue
        candidates = []
        for index, mention in enumerate(mentions):
            if index in used or "kính" in mention["object"].casefold():
                continue
            source_intent = bag_intent(mention["object"], "")
            if source_intent and intent["types"] & source_intent["types"]:
                candidates.append((index, mention, source_intent))
        if not candidates:
            normalized.append((label, english))
            continue
        exact = [candidate for candidate in candidates if candidate[2]["types"] == intent["types"]]
        if exact:
            index, mention, _ = exact[0]
        elif len(candidates) == 1:
            index, mention, _ = candidates[0]
        else:
            # A broad type overlaps many specific types; never guess which source action applies.
            normalized.append((label, english))
            continue
        used.add(index)
        verb = (mention["verb"] or mention["postverb"] or "").casefold()
        if verb:
            label_tail = re.sub(r"^(?:mang|xách|cầm|đeo)\s+", "", label.strip(), flags=re.I)
            label = f"{verb} {label_tail}".strip()
            en_verb = "holding" if verb in {"xách", "cầm"} else "wearing" if verb == "đeo" else "carrying"
            english = re.sub(r"^(?:holding|carrying|wearing|holds|carries|wears)\s+", "", english.strip(), flags=re.I)
            english = f"{en_verb} {english}".strip()
        if mention["location"]:
            if "sau lưng" not in label.casefold():
                label = f"{label} sau lưng"
            if not _BACK_LOCATION.search(english):
                english = f"{english} on the back"
        normalized.append((label, english))
    return normalized


def bag_intent(label: str, english: str) -> dict | None:
    """Classify Vietnamese wording; English alone cannot broaden a specific query."""
    vi = " ".join(re.findall(r"\w+", label.casefold()))
    if "cặp kính" in vi or "cap kinh" in vi:
        return None

    specific = None
    if "cặp tài liệu" in vi or "cặp công văn" in vi:
        specific = "briefcase"
    elif "ba lô" in vi or "balo" in vi or "ba-lo" in vi:
        specific = "backpack"
    elif "cặp sách" in vi:
        specific = "schoolbag"
    elif "cặp" in vi:
        specific = "broad"
    elif "briefcase" in english.casefold():
        specific = "briefcase"
    elif "backpack" in english.casefold() or "rucksack" in english.casefold():
        specific = "backpack"
    if not specific:
        return None

    relation = "any"
    if re.search(r"\bđeo\b", vi):
        relation = "wear"
    elif re.search(r"\b(?:xách|cầm)\b", vi):
        relation = "hand"
    elif re.search(r"\bmang\b", vi):
        relation = "carry"

    if specific == "broad":
        types = _BROAD_TYPES
    else:
        types = _BAG_TYPES[specific]
    # A bare object query remains about personal belongings, not pairs of items.
    return {
        "types": types,
        "broad": specific == "broad",
        "relation": relation,
        "back_only": "sau lưng" in vi,
        "colors": set(re.findall(r"[a-z]+", english.casefold())) & _COLORS,
        "qualifiers": set(re.findall(r"[a-z]+", english.casefold())) - _QUERY_FILLER - _COLORS - {"colored", "colour", "color"},
    }


def bag_query_terms(label: str, english: str) -> set[str] | None:
    """Return bounded FTS terms for a recognized bag query."""
    intent = bag_intent(label, english)
    if intent is None:
        return None
    # Preserve requested color and useful non-relation qualifiers.
    terms = set(intent["colors"])
    terms.update(word for word in re.findall(r"[a-z]+", english.casefold())
                 if word not in _QUERY_FILLER | {"pair", "pairs", "wear"}
                 and word not in intent["colors"])
    for name in intent["types"]:
        terms.update(re.findall(r"[a-z]+", name))
    # Plain bag facts should remain findable for the broad class.
    if intent["broad"]:
        terms.add("bag")
    return terms


def bag_verdict(label: str, english: str, facts: list[dict]) -> tuple[str, str | None] | None:
    """Match type, color and carrying relation on one positive fact."""
    intent = bag_intent(label, english)
    if intent is None:
        return None
    matches: list[str] = []
    for fact in facts:
        desc = fact.get("description", "").casefold()
        excerpt = fact.get("excerpt", "").casefold()
        if _UNCERTAIN.search(desc) or _UNCERTAIN.search(excerpt):
            continue
        primary = " ".join(re.findall(r"[a-z]+", _ADJUNCT.split(desc, maxsplit=1)[0]))
        # Explicit disposable/shopping containers and suitcases are not a cặp.
        if any(excluded in primary for excluded in _EXCLUDED):
            continue
        matched_type = any(
            re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", primary)
            for alias in intent["types"]
        )
        if not matched_type:
            continue
        primary_words = set(primary.split())
        if intent["colors"] and "logo" not in intent["qualifiers"] and not intent["colors"] <= primary_words:
            continue
        qualifiers = intent["qualifiers"]
        if qualifiers - {"logo"} and not (qualifiers - {"logo"}) <= primary_words:
            continue
        if "logo" in qualifiers:
            logo_phrase = next((part for part in re.findall(r"[^,.;]+", desc) if "logo" in part), "")
            logo_words = set(re.findall(r"[a-z]+", logo_phrase))
            if "logo" not in logo_words or not intent["colors"] <= logo_words:
                continue
        relation = fact.get("relation")
        if intent["relation"] == "carry":
            relation_ok = relation in {"holding", "carrying", "wearing"}
        elif intent["relation"] == "hand":
            relation_ok = relation == "holding" or (relation == "carrying" and bool(_HAND.search(desc)))
        elif intent["relation"] == "wear":
            relation_ok = relation == "wearing" or (relation == "carrying" and bool(_STRAP.search(desc)))
        else:
            relation_ok = relation in {"holding", "carrying", "wearing"}
        if not relation_ok:
            continue
        if intent["back_only"] and not _BACK_LOCATION.search(desc):
            continue
        matches.append(fact.get("excerpt") or fact.get("description", ""))
    if matches:
        return "match", matches[0]
    return "unknown", None
