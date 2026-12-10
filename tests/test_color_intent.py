"""Vietnamese xanh is a bounded color family, grounded on one visible fact."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.captions import facts_for_row
from footage_search.color_intent import color_variants, normalize_color_criteria
from footage_search.models import Ollama, grounded
from footage_search.retrieval import _rule


class ColorSearchEngine:
    def parse(self, query):
        return normalize_color_criteria(query, [("áo xanh", "blue upper-body clothing")])

    def evaluate(self, _criteria, _rows):
        raise AssertionError("color family decisions should use grounded facts")


class CompoundSearchEngine:
    def parse(self, query):
        assert query == "người mặc áo xanh và tai nghe"
        return normalize_color_criteria(query, [
            ("áo xanh", "blue upper-body clothing"),
            ("tai nghe", "headphones"),
        ])

    def evaluate(self, _criteria, _rows):
        return {
            row["evidence_id"]: [{
                "label": "tai nghe",
                "status": "match" if "headphones" in row["caption"] else "unknown",
                "reason": "headphones" if "headphones" in row["caption"] else None,
            }]
            for row in _rows
        }


def fact(relation, description, excerpt=None):
    return {
        "relation": relation,
        "description": description,
        "excerpt": excerpt or description,
    }


def test_parse_expands_generic_xanh_to_the_supported_color_family(monkeypatch):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "criteria": [{"vi": "áo xanh", "en": "blue upper-body clothing"}],
    })

    criteria = model.parse("người mặc áo xanh")

    assert len(criteria) == 1
    label, english = criteria[0]
    assert label == "áo xanh"
    assert {"blue", "green", "teal", "cyan", "turquoise"} <= set(english.split())
    assert " or " in english
    variants = color_variants(label, english)
    assert variants is not None
    assert len(variants) == 5


@pytest.mark.parametrize(("query", "model_color", "expected"), [
    ("người mặc áo xanh lá", "blue", "green"),
    ("người mặc áo xanh lục", "blue", "green"),
    ("người mặc áo xanh dương", "green", "blue"),
    ("người mặc áo xanh da trời", "green", "blue"),
    ("người mặc áo xanh nước biển", "green", "blue"),
])
def test_specific_xanh_qualifier_overrides_translation_color(monkeypatch, query, model_color, expected):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "criteria": [{"vi": "áo xanh", "en": f"{model_color} upper-body clothing"}],
    })

    label, english = model.parse(query)[0]

    assert expected in english.split()
    assert "or" not in english.split()
    assert label != "áo xanh"
    variants = color_variants(label, english)
    assert variants is not None and len(variants) == 1
    assert expected in variants[0][1].split()


def test_mixed_generic_and_specific_colors_bind_to_their_own_objects(monkeypatch):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "criteria": [
            {"vi": "áo xanh", "en": "blue upper-body clothing"},
            {"vi": "mũ xanh", "en": "blue baseball cap"},
        ],
    })

    criteria = model.parse("người mặc áo xanh và đội mũ xanh dương")

    assert [label for label, _ in criteria] == ["áo xanh", "mũ xanh dương"]
    assert {"blue", "green", "teal", "cyan", "turquoise"} <= set(criteria[0][1].split())
    assert "or" not in criteria[1][1].split()
    assert "blue" in criteria[1][1].split()
    assert "green" not in criteria[1][1].split()


@pytest.mark.parametrize("description", [
    "blue jacket", "navy jacket", "green shirt", "teal hoodie", "cyan coat", "turquoise blouse",
])
def test_generic_xanh_matches_family_members_on_worn_upper_body(description):
    status, reason, _ = _rule(
        "blue upper-body clothing", [fact("wearing", description)], label="áo xanh",
    )

    assert status == "match"
    assert reason == description


@pytest.mark.parametrize(("label", "english", "description"), [
    ("áo xanh lá", "blue upper-body clothing", "blue jacket"),
    ("áo xanh dương", "green upper-body clothing", "green shirt"),
])
def test_specific_green_and_blue_groups_do_not_cross_match(label, english, description):
    status, _reason, _ = _rule(english, [fact("wearing", description)], label=label)

    assert status != "match"


def test_color_and_garment_must_be_grounded_on_the_same_worn_fact():
    split_facts = [
        fact("wearing", "red shirt"),
        fact("holding", "blue cap"),
        fact("appearance", "green skin"),
    ]
    status, reason, _ = _rule(
        "blue upper-body clothing", split_facts, label="áo xanh",
    )

    assert status != "match"


def test_color_and_garment_relation_cannot_be_borrowed_from_another_fact():
    status, reason, _ = _rule(
        "blue upper-body clothing", [fact("holding", "green shirt")], label="áo xanh",
    )

    assert status == "unknown"
    assert reason is None


def test_multiple_or_uncertain_colors_remain_unknown():
    row = {"caption": "The person is wearing a green or teal jacket."}
    facts = facts_for_row(row)
    assert facts

    result = grounded(
        "áo xanh", {"status": "match", "evidence": "green or teal jacket"},
        row["caption"], "blue upper-body clothing", facts=facts,
    )

    assert result == {"label": "áo xanh", "status": "unknown", "reason": None}


def test_grounded_uses_color_family_evidence_and_preserves_specific_scope():
    caption = "The person is wearing a navy jacket."
    facts = facts_for_row({"caption": caption})

    generic = grounded(
        "áo xanh", {"status": "unknown", "evidence": ""},
        caption, "blue upper-body clothing", facts=facts,
    )
    specific_green = grounded(
        "áo xanh lá", {"status": "match", "evidence": "navy jacket"},
        caption, "green upper-body clothing", facts=facts,
    )

    assert generic == {"label": "áo xanh", "status": "match", "reason": "The person is wearing a navy jacket."}
    assert specific_green["status"] != "match"


@pytest.mark.parametrize("method", ["bm25", "exhaustive"])
def test_search_returns_only_same_observation_color_family_matches(tmp_path, method):
    app = create_app(tmp_path, ColorSearchEngine(), worker=False)
    captions = {
        "navy": "The person is wearing a navy jacket.",
        "green": "The person is wearing a green shirt.",
        "split": "The person is wearing a red shirt and is holding a blue cap.",
        "uncertain": "The person is wearing a green or teal jacket.",
    }
    with TestClient(app) as client:
        store = client.app.state.store
        for evidence_id, caption in captions.items():
            clip_id = f"clip-{evidence_id}"
            store.add(clip_id, "school", "G001", f"{clip_id}.mp4", None, "synthetic")
            run = store.claim()
            store.publish(run["run_id"], clip_id, 5000, "full", "{}", "{}", [{
                "evidence_id": evidence_id, "track_id": f"track-{evidence_id}",
                "offset_ms": 1000, "caption": caption,
            }])
        response = client.post("/api/search", json={
            "query": "người mặc áo xanh", "area": "school", "camera": "G001",
            "method": method,
        })

    assert response.status_code == 200, response.text
    payload = response.json()
    assert {row["evidence_id"] for row in payload["results"]} == {"navy", "green"}
    for row in payload["results"]:
        assert row["conditions"][0]["label"] == "áo xanh"
        assert row["conditions"][0]["status"] == "match"
        assert row["conditions"][0]["reason"]


@pytest.mark.parametrize("method", ["bm25", "exhaustive"])
def test_compound_color_and_headphones_match_same_observation_not_split_track(tmp_path, method):
    app = create_app(tmp_path, CompoundSearchEngine(), worker=False)
    rows = [
        ("full", 1000, "The person is wearing a green shirt and headphones."),
        ("shirt-only", 2000, "The person is wearing a green shirt."),
        ("headphones-only", 3000, "The person is wearing headphones."),
    ]
    with TestClient(app) as client:
        store = client.app.state.store
        clip_id = "compound-fixture"
        store.add(clip_id, "school", "G001", "compound-fixture.mp4", None, "synthetic")
        run = store.claim()
        store.publish(run["run_id"], clip_id, 5000, "full", "{}", "{}", [{
            "evidence_id": evidence_id, "track_id": "same-track",
            "offset_ms": offset, "caption": caption,
        } for evidence_id, offset, caption in rows])
        response = client.post("/api/search", json={
            "query": "người mặc áo xanh và tai nghe", "area": "school", "camera": "G001",
            "method": method,
        })

    assert response.status_code == 200, response.text
    data = response.json()
    full_matches = [row for row in data["results"] if row["matched_count"] == 2]
    assert [row["evidence_id"] for row in full_matches] == ["full"]
