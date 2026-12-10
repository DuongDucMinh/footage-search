"""Caption formats and evidence units for the retrieval pilot."""

from __future__ import annotations

import json
import re

from footage_search.upper_body import shirtless_facts


TEXT_STYLES = ("free", "free_visible", "free_grounded", "free_target")
STYLES = (*TEXT_STYLES, "lines", "json")
RELATIONS = ("wearing", "holding", "carrying", "appearance")

_PERSON = re.compile(
    r"^(?:the |a )?(?:person|individual|man|woman|boy|girl|he|she|they)\b",
    re.I,
)
_RELATION = re.compile(
    r"\b(wear(?:ing|s)?|dress(?:ed)? in|hold(?:ing|s)?|carr(?:ying|ies)|has on)\s+(.+)",
    re.I,
)
_APPEARANCE_SUBJECT = r"(?:the |a )?(?:person|individual|man|woman|boy|girl)"
_HAS_APPEARANCE = re.compile(
    rf"^{_APPEARANCE_SUBJECT}\s+has\s+(.+?\s+(?:hair|skin|skin tone|beard|mustache))$", re.I
)
_IS_BLOND = re.compile(rf"^{_APPEARANCE_SUBJECT}\s+is\s+blond(e)?$", re.I)
_PERSON_HAIR_COLOR = re.compile(
    rf"^{_APPEARANCE_SUBJECT}(?:['’]s)?\s+hair\s+is\s+(blond(e)?|black|brown|gray|grey|red|white)$",
    re.I,
)
_TARGET_PREFIX = re.compile(
    r"^(?:is |are |also |currently |visibly |(?:seen |viewed )from (?:the back|behind|above|the side) |"
    r"(?:seated|sitting|standing)(?: (?:in|on) (?:a|the) (?:chair|seat|bench)|"
    r" at (?:a|the) (?:table|desk))? )*$",
    re.I,
)
_NEGATIVE = re.compile(
    r"\b(?:not|no|none|without|absent|can't|cannot|unclear|unknown|unreadable|"
    r"occluded|obscured|hidden|possibly|appears to|looks like|maybe|likely)\b",
    re.I,
)
_BACKGROUND = re.compile(
    r"\b(?:on (?:the |a )?(?:table|desk|floor|ground|shelf|bench|chair|seat)|in the background|"
    r"(?:on|in) (?:his |her |their |the )?lap|"
    r"next to (?:the |a )?(?:table|desk|person)|nearby)\b",
    re.I,
)
_ATTRIBUTE_ONLY = re.compile(
    r"^(?:a |an )?(?:dark|light|black|blue|red|white|green|gray|grey|yellow|navy|"
    r"purple|pink|brown|beige|tan|orange|maroon|short-sleeved|long-sleeved|solid|small|large)$",
    re.I,
)
_FINITE_CLAUSE = re.compile(r"\b(?:is|are|was|were)\b", re.I)


def _fact(relation, description, excerpt):
    description = description.strip().strip(".;")
    if (not description or _NEGATIVE.search(description) or _BACKGROUND.search(description)
            or _FINITE_CLAUSE.search(description)
            or _RELATION.search(description)):
        return None
    return {"relation": relation, "description": description, "excerpt": excerpt}


def _legacy_facts(raw):
    facts = shirtless_facts(raw)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", raw):
        sentence = sentence.strip()
        if not sentence:
            continue
        statement = sentence.rstrip(".!?")
        has_appearance = _HAS_APPEARANCE.match(statement)
        is_blond = _IS_BLOND.match(statement)
        person_hair = _PERSON_HAIR_COLOR.match(statement)
        appearance = (
            has_appearance.group(1) if has_appearance else
            ("blond hair" if is_blond else None) or
            (f"{person_hair.group(1)} hair" if person_hair else None)
        )
        if appearance and not _NEGATIVE.search(appearance):
            fact = _fact("appearance", appearance, sentence)
            if fact:
                facts.append(fact)
            continue
        if _PERSON.match(sentence) or _RELATION.match(sentence):
            clauses = re.split(
                r",\s*(?:and\s+)?(?=(?:is\s+)?(?:wear|hold|carr))|"
                r"\s+and\s+(?=(?:is\s+)?(?:wear|hold|carr))",
                sentence,
                flags=re.I,
            )
            for clause in clauses:
                action = _PERSON.sub("", clause, count=1).strip()
                pair = _RELATION.search(action)
                if not pair or not _TARGET_PREFIX.fullmatch(
                    (action[:pair.start()].strip(" ,") + " ") if pair.start() else ""
                ) or _NEGATIVE.search(action[:pair.start()]):
                    continue
                verb, description = pair.groups()
                relation = (
                    "holding" if verb.lower().startswith("hold") else
                    "carrying" if verb.lower().startswith("carr") else "wearing"
                )
                prefix = []
                for part in re.split(r",\s*|\s+and\s+", description):
                    part = re.sub(r"^and\s+", "", part.strip(), flags=re.I)
                    if _ATTRIBUTE_ONLY.fullmatch(part):
                        prefix.append(part)
                        continue
                    if _NEGATIVE.search(part):
                        continue
                    modified = " ".join([*prefix, part])
                    prefix.clear()
                    fact = _fact(relation, modified, clause)
                    if fact:
                        facts.append(fact)
    return facts


def parse_caption(raw, style):
    """Parse the selected output format. Raise ValueError on broken structure."""
    if style in TEXT_STYLES:
        return _legacy_facts(raw)
    if style == "lines":
        rows = []
        for line in raw.splitlines():
            if not line.strip():
                continue
            if line.count("|") != 1:
                raise ValueError("Mỗi dòng caption cần có một dấu |.")
            relation, description = (value.strip() for value in line.split("|"))
            rows.append((relation, description, line.strip()))
    elif style == "json":
        obj = json.loads(raw)
        if not isinstance(obj, dict) or set(obj) != {"facts"} or not isinstance(obj["facts"], list):
            raise ValueError("Caption JSON cần một danh sách facts.")
        rows = []
        for fact in obj["facts"]:
            if not isinstance(fact, dict) or set(fact) != {"relation", "description"}:
                raise ValueError("Fact cần relation và description.")
            rows.append((fact["relation"], fact["description"], fact["description"]))
    else:
        raise ValueError(f"Định dạng caption không hợp lệ: {style}.")

    facts = []
    for relation, description, excerpt in rows:
        if relation not in RELATIONS or not isinstance(description, str) or not description.strip():
            raise ValueError("Quan hệ hoặc mô tả trong fact không hợp lệ.")
        fact = _fact(relation, description, excerpt)
        if fact:
            facts.append(fact)
    return facts


def facts_for_row(row):
    facts = row.get("facts")
    if facts is None:
        return parse_caption(row["caption"], "free")
    # Recover only explicit upper-body evidence from old captions. Do not infer
    # missing clothing from an otherwise nonempty accessories-only fact list.
    extra = shirtless_facts(row["caption"])
    existing = {(fact["relation"], fact["description"]) for fact in facts}
    return [*facts, *(fact for fact in extra if (fact["relation"], fact["description"]) not in existing)]


def decode_caption(raw, style):
    """Keep valid facts from partial line output, then try conservative legacy parsing."""
    try:
        return parse_caption(raw, style), True
    except ValueError:
        facts = []
        if style == "lines":
            for line in raw.splitlines():
                if "|" in line:
                    try:
                        facts.extend(parse_caption(line, "lines"))
                    except ValueError:
                        continue
        return facts or parse_caption(raw, "free"), False


def format_facts(facts):
    return ". ".join(f"{fact['relation']} {fact['description']}" for fact in facts)
