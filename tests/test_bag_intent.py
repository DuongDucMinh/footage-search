"""Regression coverage for broad Vietnamese bag and carrying queries."""

import pytest

from footage_search.bag_intent import bag_intent, bag_query_terms, bag_verdict
from footage_search.captions import parse_caption
from footage_search.models import Ollama


def fact(relation, description):
    return {"relation": relation, "description": description, "excerpt": description}


@pytest.mark.parametrize(("description", "relation"), [
    ("black briefcase", "holding"),
    ("blue backpack", "carrying"),
    ("schoolbag", "wearing"),
    ("dark duffel bag over the shoulder", "carrying"),
])
def test_bare_couple_query_covers_personal_bag_types_and_relations(description, relation):
    assert bag_verdict("cặp", "pair", [fact(relation, description)]) == (
        "match", description,
    )


def test_broad_couple_query_terms_cover_bag_family_but_not_pair_only():
    terms = bag_query_terms("cặp", "pair")
    assert {"backpack", "rucksack", "schoolbag", "briefcase", "bag"} <= terms
    assert "pair" not in terms


@pytest.mark.parametrize("description", [
    "paper bag", "plastic bag", "shopping bag", "suitcase", "luggage",
])
def test_broad_couple_query_excludes_disposable_shopping_and_luggage(description):
    assert bag_verdict("mang cặp", "carrying a bag", [fact("carrying", description)]) == (
        "unknown", None,
    )


@pytest.mark.parametrize("description", [
    "dark-colored bag or item in their left hand",
    "possibly a black backpack",
    "unclear bag-like item",
])
def test_ambiguous_bag_description_remains_unverified(description):
    assert bag_verdict("mang cặp", "carrying a bag", [fact("carrying", description)]) == (
        "unknown", None,
    )


def test_uncertainty_in_caption_excerpt_is_not_lost_when_parser_splits_bag_fact():
    caption = (
        "They are wearing dark pants and appear to be holding a light-colored, "
        "possibly patterned, bag."
    )
    facts = parse_caption(caption, "free")
    assert any(fact["description"] == "bag" for fact in facts)
    assert bag_verdict("cặp", "pair", facts) == ("unknown", None)


def test_specific_briefcase_query_does_not_expand_to_backpack():
    assert bag_verdict(
        "cặp tài liệu", "holding a briefcase", [fact("holding", "black backpack")]
    ) == ("unknown", None)
    assert bag_verdict(
        "cặp tài liệu", "holding a briefcase", [fact("holding", "black briefcase")]
    ) == ("match", "black briefcase")


def test_specific_backpack_query_does_not_expand_to_all_bags():
    assert bag_verdict(
        "ba lô", "wearing a backpack", [fact("wearing", "black shoulder bag")]
    ) == ("unknown", None)
    assert bag_verdict(
        "ba lô", "wearing a backpack", [fact("wearing", "black rucksack")]
    ) == ("match", "black rucksack")


def test_hand_action_matches_hand_evidence_but_not_worn_backpack():
    assert bag_verdict(
        "xách ba lô", "wearing a backpack", [fact("holding", "blue backpack")]
    ) == ("match", "blue backpack")
    assert bag_verdict(
        "xách ba lô", "wearing a backpack", [fact("wearing", "blue backpack")]
    ) == ("unknown", None)
    assert bag_verdict(
        "xách ba lô", "wearing a backpack",
        [fact("carrying", "blue backpack by the handle")],
    ) == ("match", "blue backpack by the handle")


def test_worn_action_matches_worn_evidence_but_not_handheld_briefcase():
    assert bag_verdict(
        "đeo ba lô", "wearing a backpack", [fact("wearing", "black backpack")]
    ) == ("match", "black backpack")
    assert bag_verdict(
        "đeo ba lô", "wearing a backpack", [fact("holding", "black backpack")]
    ) == ("unknown", None)
    assert bag_verdict(
        "đeo ba lô", "wearing a backpack",
        [fact("carrying", "black backpack with a strap over the shoulder")],
    ) == ("match", "black backpack with a strap over the shoulder")
    # Naming an object "backpack" does not prove where it is being carried.
    assert bag_verdict(
        "đeo ba lô", "wearing a backpack", [fact("carrying", "black backpack")]
    ) == ("unknown", None)


def test_back_only_requires_location_evidence_not_just_backpack_subtype():
    assert bag_intent("đeo ba lô sau lưng", "wearing a backpack") is not None
    assert bag_verdict(
        "đeo ba lô sau lưng", "wearing a backpack", [fact("wearing", "black backpack")]
    ) == ("unknown", None)


def test_carry_query_accepts_holding_carrying_and_wearing():
    for relation in ("holding", "carrying", "wearing"):
        assert bag_verdict(
            "mang cặp", "carrying a bag", [fact(relation, "black backpack")]
        ) == ("match", "black backpack")


def test_mang_ba_lo_is_broad_across_hand_carried_and_worn_forms():
    for relation, description in (
        ("holding", "black backpack"),
        ("carrying", "black backpack"),
        ("wearing", "black backpack"),
    ):
        assert bag_verdict(
            "mang ba lô", "carrying a backpack", [fact(relation, description)]
        ) == ("match", description)


def test_color_must_be_on_same_bag_fact_and_bag_must_be_attached_to_person():
    facts = [
        fact("carrying", "black backpack"),
        fact("holding", "white briefcase"),
    ]
    assert bag_verdict("mang cặp đen", "carrying a black bag", facts) == (
        "match", "black backpack",
    )
    assert bag_verdict(
        "mang cặp đen", "carrying a black bag", [fact("appearance", "black bag nearby")]
    ) == ("unknown", None)


def test_bag_color_must_not_be_taken_from_its_logo():
    assert bag_verdict(
        "mang ba lô đỏ", "carrying a red backpack",
        [fact("carrying", "black backpack with a red logo")],
    ) == ("unknown", None)


def test_explicit_couple_sunglasses_is_outside_bag_intent():
    assert bag_intent("cặp kính", "pair of sunglasses") is None


@pytest.mark.parametrize(("query", "model_vi", "model_en", "expected"), [
    ("Tìm người mang ba lô", "ba lô", "wearing a backpack",
     ("mang ba lô", "carrying a backpack")),
    ("Tìm người cầm cặp tài liệu", "cặp tài liệu", "holding a briefcase",
     ("cầm cặp tài liệu", "holding a briefcase")),
    ("Tìm người đeo ba lô", "ba lô", "carrying a backpack",
     ("đeo ba lô", "wearing a backpack")),
    ("Tìm người mang ba lô sau lưng", "ba lô", "carrying a backpack",
     ("mang ba lô sau lưng", "carrying a backpack on the back")),
    ("Tìm người ba lô xách tay", "ba lô", "wearing a backpack",
     ("xách ba lô", "holding a backpack")),
    ("Tìm người cặp tài liệu cầm tay", "cặp tài liệu", "wearing a briefcase",
     ("cầm cặp tài liệu", "holding a briefcase")),
])
def test_parse_restores_bag_action_from_user_query(monkeypatch, query, model_vi, model_en, expected):
    engine = Ollama()
    monkeypatch.setattr(engine, "chat", lambda *_args: {
        "criteria": [{"vi": model_vi, "en": model_en}],
    })
    assert engine.parse(query) == [expected]


def test_parse_maps_mixed_bag_actions_by_specific_object_when_model_reorders(monkeypatch):
    engine = Ollama()
    monkeypatch.setattr(engine, "chat", lambda *_args: {
        "criteria": [
            {"vi": "ba lô", "en": "wearing a backpack"},
            {"vi": "cặp", "en": "holding a bag"},
        ],
    })
    assert engine.parse("Tìm người cầm cặp và đeo ba lô") == [
        ("đeo ba lô", "wearing a backpack"),
        ("cầm cặp", "holding a bag"),
    ]
