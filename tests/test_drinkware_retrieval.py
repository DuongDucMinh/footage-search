"""Regression coverage for broad cup queries and specific mug evidence."""
from __future__ import annotations

from contextlib import contextmanager
import sqlite3

from footage_search.captions import facts_for_row
from footage_search.models import grounded
from footage_search.retrieval import (
    SearchOptions,
    _documents,
    _keyword_scores,
    _rule,
)
from footage_search.search import search


class MemoryIndex:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")

    @contextmanager
    def connect(self):
        yield self.db

    def close(self):
        self.db.close()


def observation(evidence_id: str, caption: str, facts=None):
    return {
        "evidence_id": evidence_id,
        "track_id": "track-1",
        "offset_ms": 1000,
        "caption": caption,
        "facts": facts if facts is not None else facts_for_row({"caption": caption}),
    }


def bm25_ids(rows, criteria):
    store = MemoryIndex()
    try:
        docs = list(_documents(rows, "chunk"))
        ranked, _ = _keyword_scores(store.db, docs, criteria, SearchOptions(method="bm25"), 100)
        return ranked
    finally:
        store.close()


def test_bm25_broad_cup_query_finds_mug_but_specific_mug_query_does_not_find_generic_cup():
    mug = observation("held-mug", "The person is holding a white mug with a logo.")
    cup = observation("held-cup", "The person is holding a white cup in their right hand.")
    rows = [mug, cup]

    broad = bm25_ids(rows, [("cầm cốc", "holding cup")])["cầm cốc"]
    specific = bm25_ids(rows, [("cầm cốc lớn", "holding mug")])["cầm cốc lớn"]

    assert {"held-mug", "held-cup"} <= set(broad)
    assert "held-mug" in specific
    assert "held-cup" not in specific


def test_rule_and_grounding_match_mug_for_cup_but_keep_mug_query_specific():
    mug_caption = "The person is holding a white mug with a logo."
    mug_facts = facts_for_row({"caption": mug_caption})
    cup_caption = "The person is holding a white cup in their right hand."
    cup_facts = facts_for_row({"caption": cup_caption})

    assert _rule("holding cup", mug_facts, "cầm cốc") == (
        "match", mug_caption, False,
    )
    assert _rule("holding mug", cup_facts, "cầm cốc lớn")[0] == "unknown"
    assert grounded("cầm cốc", {"status": "unknown", "evidence": ""},
                    mug_caption, "holding cup", facts=mug_facts) == {
        "label": "cầm cốc", "status": "match", "reason": mug_caption,
    }
    assert grounded("cầm cốc lớn", {"status": "match", "evidence": cup_caption},
                    cup_caption, "holding mug", facts=cup_facts)["status"] == "unknown"


def test_color_and_holding_relation_must_belong_to_the_same_drinkware_fact():
    white_caption = "The person is holding a white mug."
    white_mug = facts_for_row({"caption": white_caption})
    mixed_caption = "The person is holding a red mug. The person is wearing a white shirt."
    red_mug_plus_white_shirt = facts_for_row({
        "caption": mixed_caption
    })
    worn_caption = "The person is wearing a mug-shaped pendant."
    worn_mug = facts_for_row({"caption": worn_caption})

    assert _rule("holding white cup", white_mug, "cầm cốc trắng")[0] == "match"
    assert _rule("holding white cup", red_mug_plus_white_shirt, "cầm cốc trắng")[0] != "match"
    assert _rule("holding cup", worn_mug, "cầm cốc")[0] != "match"
    assert grounded("cầm cốc trắng", {"status": "match", "evidence": "white shirt"},
                    mixed_caption, "holding white cup", facts=red_mug_plus_white_shirt)["status"] != "match"
    assert grounded("cầm cốc", {"status": "match", "evidence": worn_caption},
                    worn_caption, "holding cup", facts=worn_mug)["status"] == "unknown"


def test_nearby_or_tabletop_coffee_cup_remains_unknown_for_holding_query():
    captions = (
        "The person is standing near a white cup on the table.",
        "A coffee cup is on the table near the person's hand.",
    )
    for caption in captions:
        facts = facts_for_row({"caption": caption})
        assert not any(fact["relation"] == "holding" for fact in facts)
        assert _rule("holding cup", facts, "cầm cốc")[0] == "unknown"
        assert grounded("cầm cốc", {"status": "match", "evidence": caption},
                        caption, "holding cup", facts=facts)["status"] == "unknown"


def test_exhaustive_search_uses_drinkware_rule_without_model_and_keeps_scenery_unknown(tmp_path):
    mug = observation("held-mug", "The person is holding a white mug with a logo.")
    tabletop = observation("table-cup", "A coffee cup is on the table near the person's hand.")
    for row in (mug, tabletop):
        row["run_id"] = "run-1"

    class SearchStore:
        root = tmp_path

        def clips(self):
            return [{"clip_id": "clip-1", "area": "room", "camera": "TRO-2",
                "label": "fixture", "recorded_at": None, "published_run": "run-1",
                "status": "ready", "duration_ms": 5000, "coverage": "full"}]

        def observations(self, run_id):
            assert run_id == "run-1"
            return [mug, tabletop]

    class NoInference:
        def evaluate(self, *_args):
            raise AssertionError("drinkware rule should decide without model inference")

    result = search(SearchStore(), NoInference(), "người cầm cốc", "room", "TRO-2",
        options=SearchOptions(method="exhaustive"), criteria=[("cầm cốc", "holding cup")])

    assert [row["evidence_id"] for row in result["results"]] == ["held-mug"]
    assert result["results"][0]["conditions"] == [
        {"label": "cầm cốc", "status": "match",
         "reason": "The person is holding a white mug with a logo."}
    ]
    assert result["unknown"] is True
