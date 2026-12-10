"""Ground shirtless queries in explicit visible upper-body evidence, never omission."""
from __future__ import annotations

import re


_VI = re.compile(
    r"\b(?:cởi\s+trần|ở\s+trần|để\s+trần\s+thân\s+trên|"
    r"không\s+(?:hề\s+)?mặc\s+áo(?:\s+(?:nào|gì))?)"
    r"(?=$|[,.!?;:]|\s+(?:và|nhưng|đang|cầm|đeo|ở|tại|trong|có|lúc|khi|đứng|ngồi|đi|với)\b)",
    re.I,
)
_EN_QUERY = re.compile(
    r"^(?:(?:a |the )?person (?:is )?)?(?:shirtless|bare[- ]chested|"
    r"bare (?:chest|torso|upper[- ]body)|(?:not wearing|without) (?:a |any )?"
    r"(?:shirt|top|upper[- ]body (?:clothing|garment)))$", re.I,
)
_UNCERTAIN = re.compile(
    r"\b(?:unclear|uncertain|possibly|maybe|apparently|appears|looks|hidden|occluded|"
    r"obscured|unknown|cannot|can't|not visible|partly|partially)\b", re.I,
)
_TARGET = r"(?:(?:the|a|this)\s+)?(?:target\s+)?(?:person|man|woman|individual|he|she)"
_STATE = re.compile(
    rf"^{_TARGET}\s+(?:is\s+(?:clearly\s+|visibly\s+)?(?:shirtless|bare[- ]chested)\b|"
    r"has\s+(?:a\s+)?(?:bare|uncovered)\s+(?:chest|torso|upper[- ]body)\b|"
    r"is\s+not\s+wearing\s+(?:a\s+|any\s+)?(?:shirt|top|upper[- ]body (?:clothing|garment))\b|"
    r"is\s+wearing\s+(?:a\s+)?shirtless\s+upper\s+body\b)", re.I,
)
_BODY = re.compile(r"^(?:shirtless|bare[- ]chested|(?:bare|uncovered) (?:chest|torso|upper[- ]body))$", re.I)
_UPPER = re.compile(
    r"\b(?:t[- ]?shirts?|shirts?|jackets?|coats?|blouses?|sweaters?|hoodies?|sweatshirts?|"
    r"vests?|cardigans?|tops?|dresses?|robes?|upper[- ]body (?:clothing|garments?))\b", re.I,
)
_EXTRA_PERSON = re.compile(r"\b(?:another|other person|background|someone else)\b", re.I)


def _vi_mentions(text):
    return [match for match in _VI.finditer(text) if not re.search(
        r"\b(?:không|chưa|chẳng|đừng)\s*$", text[:match.start()], re.I)]


def is_shirtless_query(label, english=""):
    label = label.strip().rstrip(".!?")
    short = re.sub(r"^(?:một người|người đàn ông|người)\s+", "", label, flags=re.I)
    if any(match.span() == (0, len(short)) for match in _vi_mentions(short)):
        return True
    # English emitted by a model must not override a more specific Vietnamese
    # negative or a compound appearance criterion.
    if re.search(r"\b(?:áo|mặc|trần|không|chưa|chẳng)\b", label, re.I):
        return False
    return bool(_EN_QUERY.fullmatch(english.strip()) or _EN_QUERY.fullmatch(label))


def preserve_shirtless_query(query, criteria):
    """Repair a dropped negated appearance without broadening colored/subtype negatives."""
    if not _vi_mentions(query):
        return criteria
    result = []
    for label, english in criteria:
        if is_shirtless_query(label, english):
            continue
        # Small parsers sometimes collapse the entire request into 'person' or
        # invert an unqualified 'shirt'. Keep all other attributes intact.
        if label.strip().casefold() in {"người", "một người", "person", "áo", "mặc áo"}:
            continue
        result.append((label, english))
    return [("không mặc áo", "shirtless"), *result]


def shirtless_facts(caption):
    facts = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", caption):
        statement = sentence.strip().rstrip(".!?")
        if not statement or _UNCERTAIN.search(statement) or _EXTRA_PERSON.search(statement):
            continue
        if _STATE.match(statement):
            facts.append({"relation": "appearance", "description": "shirtless", "excerpt": sentence.strip()})
    return facts


def shirtless_verdict(label, english, facts):
    if not is_shirtless_query(label, english):
        return None
    bare, covered = [], []
    for fact in facts:
        text = fact.get("description", "").strip()
        if _UNCERTAIN.search(text) or _EXTRA_PERSON.search(text) or re.search(r"\b(?:no|not|without)\b", text, re.I):
            continue
        reason = fact.get("excerpt") or text
        if fact.get("relation") == "appearance" and _BODY.fullmatch(text):
            bare.append(reason)
        elif fact.get("relation") == "wearing":
            if re.fullmatch(r"(?:a |the )?shirtless upper body", text, re.I):
                bare.append(reason)
            elif _UPPER.search(re.split(r"\b(?:with|featuring|including|on|under|over)\b", text, maxsplit=1)[0]):
                covered.append(reason)
    if bare and not covered:
        return "match", bare[0]
    if covered and not bare:
        return "mismatch", covered[0]
    return "unknown", None
