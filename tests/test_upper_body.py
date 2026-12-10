"""Negative upper-body criteria stay grounded in explicit positive evidence."""
from __future__ import annotations

from footage_search.captions import facts_for_row
from footage_search.models import Ollama, grounded
from footage_search.upper_body import (
    is_shirtless_query,
    preserve_shirtless_query,
    shirtless_facts,
    shirtless_verdict,
)


def test_parser_preserves_negative_shirt_query_when_model_returns_only_person(monkeypatch):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "criteria": [{"vi": "người", "en": "person"}],
    })

    criteria = model.parse("người không mặc áo")

    assert criteria == [("không mặc áo", "shirtless")]


def test_shirtless_intent_does_not_swallow_color_or_other_qualifiers():
    assert is_shirtless_query("không mặc áo")
    assert not is_shirtless_query("không mặc áo đỏ")
    assert not is_shirtless_query("không mặc áo khoác")

    generic = [("người", "person")]
    assert preserve_shirtless_query("người không mặc áo", generic) == [
        ("không mặc áo", "shirtless"),
    ]
    assert preserve_shirtless_query("người không mặc áo đỏ", generic) == generic


def test_negative_context_and_qualified_color_are_not_rewritten_from_model_english():
    assert not is_shirtless_query("không cởi trần", "shirtless")
    assert not is_shirtless_query("người không mặc áo đỏ", "shirtless")
    assert preserve_shirtless_query("người không mặc áo đỏ", [("áo đỏ", "shirtless")]) == [
        ("áo đỏ", "shirtless"),
    ]
    explicit_bare = shirtless_facts("The person is shirtless.")
    assert shirtless_verdict("không cởi trần", "shirtless", explicit_bare) is None
    assert shirtless_verdict("không mặc áo đỏ", "shirtless", explicit_bare) is None


def test_repair_preserves_an_independent_appearance_criterion():
    criteria = [("người", "person"), ("đeo kính", "wearing glasses")]

    assert preserve_shirtless_query("người không mặc áo và đeo kính", criteria) == [
        ("không mặc áo", "shirtless"), ("đeo kính", "wearing glasses"),
    ]


def test_only_explicit_shirtless_caption_sentence_becomes_body_evidence():
    facts = shirtless_facts("The person is shirtless. Appearance unclear.")

    assert facts == [{
        "relation": "appearance",
        "description": "shirtless",
        "excerpt": "The person is shirtless.",
    }]
    assert shirtless_facts("The person is not wearing any visible clothing.") == []
    assert shirtless_facts("No visible garments; appearance unclear.") == []


def test_facts_for_row_recovers_explicit_body_evidence_from_legacy_caption():
    row = {
        "caption": "The person is shirtless. Appearance unclear.",
        # Older live jobs persisted these parsed accessories but not the new body fact.
        "facts": [{
            "relation": "wearing", "description": "glasses with a clear frame",
            "excerpt": "glasses with a clear frame",
        }],
    }

    facts = facts_for_row(row)

    assert any(item["description"] == "glasses with a clear frame" for item in facts)
    assert any(item == {
        "relation": "appearance", "description": "shirtless",
        "excerpt": "The person is shirtless.",
    } for item in facts)


def test_shirtless_verdict_distinguishes_positive_clothing_and_unknown():
    bare = shirtless_facts("The person is shirtless.")
    clothed = facts_for_row({"caption": "The person is wearing a red shirt."})
    unclear = facts_for_row({"caption": "Appearance unclear."})

    assert shirtless_verdict("không mặc áo", "shirtless", bare) == (
        "match", "The person is shirtless.",
    )
    assert shirtless_verdict("không mặc áo", "shirtless", clothed) == (
        "mismatch", "The person is wearing a red shirt.",
    )
    assert shirtless_verdict("không mặc áo", "shirtless", unclear) == (
        "unknown", None,
    )
    # Contradictory evidence in one observation is ambiguous, not a verified hit.
    both = shirtless_facts("The person is shirtless. The person is wearing a red shirt.")
    both += facts_for_row({"caption": "The person is wearing a red shirt."})
    assert shirtless_verdict("không mặc áo", "shirtless", both) == (
        "unknown", None,
    )


def test_grounded_query_never_turns_missing_caption_detail_into_a_negative():
    result = grounded(
        "không mặc áo", {"status": "unknown", "evidence": ""},
        "Appearance unclear.", "shirtless",
        facts=facts_for_row({"caption": "Appearance unclear."}),
    )

    assert result == {"label": "không mặc áo", "status": "unknown", "reason": None}


def test_mixed_query_keeps_shirtless_unknown_when_only_accessory_is_confirmed():
    caption = "The person is wearing glasses with a clear frame. Appearance unclear."
    facts = facts_for_row({"caption": caption})

    shirtless = grounded(
        "không mặc áo", {"status": "match", "evidence": "glasses"},
        caption, "shirtless", facts=facts,
    )
    glasses = grounded(
        "đeo kính", {"status": "match", "evidence": "glasses with a clear frame"},
        caption, "wearing glasses", facts=facts,
    )

    assert shirtless == {"label": "không mặc áo", "status": "unknown", "reason": None}
    assert glasses == {
        "label": "đeo kính", "status": "match", "reason": "glasses with a clear frame",
    }
