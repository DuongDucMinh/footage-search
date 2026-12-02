"""Conservative text grounding for person descriptors in an evidence caption."""

import re


_SUBJECTS = {
    "female_child": (
        r"bé gái|trẻ em gái|em bé gái|cô bé",
        r"girl|(?:little|young|preteen|school age) girl|female child",
        r"(?:little|preteen|school[- ]age) girl|female child",
    ),
    "male_child": (
        r"bé trai|trẻ em trai|em bé trai|cậu bé",
        r"boy|(?:little|young|preteen|school age) boy|male child",
        r"(?:little|preteen|school[- ]age) boy|male child",
    ),
    "child": (r"trẻ em|đứa trẻ|em bé|bé", r"child|kid|baby|toddler", r"child|baby|toddler"),
}
_GENERIC_ENGLISH = {"", "person", "a person", "the person"}
_TARGET_SUBJECT = re.compile(
    r"^(?:(?:the |this )?(?:image|crop|frame) shows |(?P<explicit>(?:the )?target person is ))?"
    r"(?:a |an |the )?(?P<subject>" + "|".join(f"(?:{row[2]})" for row in _SUBJECTS.values()) + r")"
    r"\b",
    re.I,
)
_TARGET_ACTION = re.compile(
    r"^\s+(?:is (?:wearing|standing|sitting|seated|walking|running|holding|carrying)|"
    r"wears|stands|sits|walks|runs|holds|carries)\b",
    re.I,
)
_EXPLICIT_ACTION = re.compile(r"^\s+(?:wearing|holding|carrying)\b", re.I)
_SCENE_SUBJECT = re.compile(
    r"\b(?:in the background|in the distance|out of focus|the target(?: person)?)\b", re.I,
)


def _criterion_types(text, index):
    text = " ".join(re.findall(r"\w+", text.casefold()))
    text = re.sub(r"^(?:a|an|the) ", "", text) if index == 1 else text
    exact = next((kind for kind, parts in _SUBJECTS.items() if re.fullmatch(parts[index], text)), None)
    # A compound criterion needs more than subject evidence. Still catch its age term.
    child_phrase = any(re.match(rf"(?:{parts[index]})\b", text) for parts in _SUBJECTS.values())
    return exact, child_phrase


def subject_verdict(label, english, caption):
    """Return a subject decision, or None for a criterion handled by ordinary verification."""
    vi_kind, vi_contains_subject = _criterion_types(label, 0)
    en_kind, en_contains_subject = _criterion_types(english, 1)
    if not (vi_kind or en_kind or vi_contains_subject or en_contains_subject):
        return None
    required = vi_kind or en_kind
    if not vi_kind or (not en_kind and english.strip().casefold() not in _GENERIC_ENGLISH):
        return "unknown", None
    if vi_kind and en_kind and vi_kind != en_kind:
        if "child" not in (vi_kind, en_kind):
            return "unknown", None
        required = en_kind if vi_kind == "child" else vi_kind

    first_sentence = re.split(r"[.!?]", caption.strip(), maxsplit=1)[0]
    target = _TARGET_SUBJECT.match(first_sentence)
    if not target or _SCENE_SUBJECT.search(first_sentence, target.end()):
        return "unknown", None
    suffix = first_sentence[target.end():]
    if suffix and not (_TARGET_ACTION.match(suffix) or (target["explicit"] and _EXPLICIT_ACTION.match(suffix))):
        return "unknown", None
    subject = target["subject"]
    accepted = {required}
    if required == "child":
        accepted.update(("female_child", "male_child"))
    if any(re.fullmatch(_SUBJECTS[kind][2], subject, re.I) for kind in accepted):
        return "match", subject
    return "unknown", None
