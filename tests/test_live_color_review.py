"""Focused live garment review with synthetic observations and a metered image model."""
from contextlib import closing
import sqlite3

import pytest

from footage_search.captions import parse_caption
from footage_search.garment_review import color_garment_criterion, fact_key, verify_candidates
from footage_search.retrieval import SearchOptions
from footage_search.search import search


WHITE = ("áo trắng", "white upper-body clothing")


class Reviewer:
    def __init__(self, name):
        self.model = str(name)
        self.claims = []

    def review_garment(self, scene, crop, description):
        self.claims.append(description)
        return {"status": "match", "target_confirmed": True, "reason": "confirmed on target"}

    def evaluate(self, criteria, rows):
        pytest.fail("An image-reviewed colour must not be re-scored as free text.")


class Snapshot:
    def __init__(self, root, captions):
        self.root, self.captions, self.loaded = root, captions, []

    def connect(self):
        return closing(sqlite3.connect(":memory:"))

    def clips(self):
        return [{"clip_id": "session", "camera": "fixture", "label": "session", "area": "demo",
                 "published_run": "session", "recorded_at": None, "coverage": "full"}]

    def observations(self, run_id):
        for index, caption in enumerate(self.captions):
            yield {"evidence_id": str(index), "run_id": run_id, "track_id": str(index),
                   "offset_ms": 1000 * index, "caption": caption, "overlap_detected": False}

    def garment_images(self, row):
        self.loaded.append(row["evidence_id"])
        return b"marked", row["evidence_id"].encode()


@pytest.mark.parametrize("method", ["exhaustive", "bm25"])
@pytest.mark.parametrize("representation", ["chunk", "whole"])
def test_sole_image_call_goes_to_right_colour_and_region(tmp_path, method, representation):
    store = Snapshot(tmp_path, [
        "The person is wearing a black jacket with a white collar and white trousers.",
        "The person is wearing a black or white shirt.",
        "The person is wearing black pants and a white cardigan.",
    ])
    reviewer = Reviewer(tmp_path)
    result = search(store, reviewer, WHITE[0], "demo", criteria=[WHITE],
                    options=SearchOptions(method=method, representation=representation,
                                          verify_limit=1, debug=True))
    assert store.loaded == ["2"]
    assert reviewer.claims == ["a white cardigan"]
    assert result["trace"]["counts"]["garment_image_calls"] == 1
    assert not result["coverage"]["verification_partial"]
    assert result["trace"]["debug"]["verdicts"]["0"][0]["status"] == "unknown"
    assert [row["evidence_id"] for row in result["results"]] == ["2"]
    assert result["results"][0]["conditions"] == [
        {"label": "áo trắng", "status": "match", "reason": "a white cardigan"}]


@pytest.mark.parametrize(("criterion", "description"), [
    (("quần màu xám", "grey trousers"), "gray pants"),
    (("Mặc áo màu đỏ", "wearing a red shirt"), "red T-shirt"),
    (("áo xanh dương", "blue upper-body clothing"), "navy jacket"),
    (("quần đen", "black pants"), "black trousers"),
])
def test_selective_review_keeps_aliases_and_verified_fact_only(tmp_path, criterion, description):
    reviewer = Reviewer(tmp_path)
    caption = f"The person is wearing a white vest and {description}."
    row = {"caption": caption, "facts": parse_caption(caption, "free")}
    rows, calls, partial = verify_candidates(
        [row], reviewer, lambda _: (b"scene", b"crop"), limit=1,
        color_criterion=color_garment_criterion([criterion]))
    assert reviewer.claims == [description] and calls == 1 and not partial
    assert rows[0]["caption"] == "wearing " + description
    assert rows[0]["facts"][0]["excerpt"] == description
    assert row["facts"][1]["excerpt"] == caption


@pytest.mark.parametrize("criteria", [
    [WHITE, ("quần đen", "black pants")],
    [("áo xanh", "blue or green upper-body clothing")],
    [("áo đen", "white shirt")],
    [("áo trắng", "holding a white shirt")],
    [("quần dài đen", "long black pants")],
    [("không mặc áo trắng", "white shirt")],
    [("áo màu trắng", "white pants")],
    [("áo trắng", "white top")],  # exhaustive search can require textual synonym resolution
])
def test_ambiguous_or_compound_criteria_use_normal_review(criteria):
    assert color_garment_criterion(criteria) is None


@pytest.mark.parametrize("method", ["exhaustive", "bm25"])
def test_unreviewed_matching_claim_stays_unknown_when_budget_runs_out(tmp_path, method):
    store = Snapshot(tmp_path, ["The person is wearing a white shirt."] * 2)
    result = search(store, Reviewer(tmp_path), WHITE[0], "demo", criteria=[WHITE],
                    options=SearchOptions(method=method, verify_limit=1, debug=True))
    assert result["coverage"]["verification_partial"] and result["unknown"]
    assert [row["evidence_id"] for row in result["results"]] == ["0"]
    assert result["trace"]["debug"]["verdicts"]["1"] == [
        {"label": WHITE[0], "status": "unknown", "reason": None}]


@pytest.mark.parametrize("persisted", [False, True])
def test_background_person_contradicts_a_positive_garment_review(tmp_path, persisted):
    reviewer = Reviewer(tmp_path)
    caption = "The person is wearing a white shirt."
    row = {"caption": caption, "facts": parse_caption(caption, "free")}
    verdict = {"status": "match", "target_confirmed": True,
               "reason": "The person behind the target is wearing the white shirt."}
    if persisted:
        row["garment_reviews"] = [dict(verdict, fact_key=fact_key(row["facts"][0]))]
    else:
        reviewer.review_garment = lambda *_: verdict
    rows, calls, _ = verify_candidates(
        [row], reviewer, lambda _: (b"scene", b"crop"), color_criterion=WHITE)
    assert calls == (0 if persisted else 1)
    assert rows[0]["facts"] == [] and rows[0]["caption"] == ""


@pytest.mark.parametrize("tone, expected", [(30, 0), (230, 1)])
def test_repeated_white_claim_on_dark_target_is_not_confirmed_by_background(tmp_path, tone, expected):
    import cv2
    import numpy as np

    image = np.full((112, 128, 3), 245, np.uint8)
    image[:, 28:100] = tone
    ok, crop = cv2.imencode(".jpg", image)
    assert ok
    caption = "The person is wearing a dark blue shirt. " + "The person is wearing a white shirt. " * 5
    source = {"caption": caption, "facts": parse_caption(caption, "free")}
    rows, calls, partial = verify_candidates(
        [source], Reviewer(tmp_path), lambda row: (b"marked", crop.tobytes()), color_criterion=WHITE)
    assert len(rows[0]["facts"]) == calls == expected
    assert partial is (not expected)
    assert len(source["facts"]) == 6


def test_full_hit_saves_reviews_only_within_same_run_and_track(tmp_path):
    reviewer = Reviewer(tmp_path)
    rows = [{"run_id": run, "track_id": track, "offset_ms": offset,
             "evidence_id": str(i), "caption": "The person is wearing a white shirt."}
            for i, (run, track, offset) in enumerate([
                ("a","1",7000), ("b","1",1500), ("a","1",900), ("a","2",900)])]
    loaded = []

    def images(row):
        loaded.append(row["evidence_id"])
        return b"marked", row["evidence_id"].encode()

    reviewed, calls, partial = verify_candidates(rows, reviewer, images, color_criterion=WHITE)
    assert not partial and calls == 3
    assert loaded == ["2", "1", "3"]
    assert [row["evidence_id"] for row in reviewed] == ["0", "1", "2", "3"]
    assert [bool(row["facts"]) for row in reviewed] == [False, True, True, True]


def test_live_caption_and_garment_verdict_have_separate_generation_budgets(monkeypatch):
    import json
    from io import BytesIO
    from footage_search.live.model import LiveOllama
    from footage_search.models import ModelError

    budgets = []
    def reply(request, timeout):
        data = json.loads(request.data)
        budgets.append(data["options"]["num_predict"])
        text = '{"status":"match"' if "format" in data else "The person wears a white shirt. The"
        return BytesIO(json.dumps({"done_reason":"length", "message":{"content":text}}).encode())

    monkeypatch.setattr("footage_search.live.model.urlopen", reply)
    model = LiveOllama()
    assert model.caption_variant("crop", "free_target") == "The person wears a white shirt."
    with pytest.raises(ModelError):
        model.review_garment("scene", "crop", "white shirt")
    assert budgets == [96, 128]


@pytest.mark.parametrize("central_white, overlap, large, expected", [
    (False, True, False, 0),
    (True, True, False, 1),
    (False, False, False, 1),
    (False, True, True, 1),
])
def test_white_foreground_on_small_overlapping_person(tmp_path, central_white, overlap, large, expected):
    import cv2
    import numpy as np

    image = np.full((160, 96, 3), (102, 150, 191), np.uint8)
    image[92:] = 230  # a bright shoulder crossing the lower crop
    image[:, :20] = 230
    if central_white:
        image[46:88, 34:62] = 195
    ok, crop = cv2.imencode(".jpg", image)
    assert ok
    caption = "The person is wearing a white shirt."
    row = {"caption": caption, "facts": parse_caption(caption, "free"),
           "bbox": [0.3, 0.2, 0.8 if large else 0.43, 0.7], "overlap_detected": overlap}
    rows, calls, partial = verify_candidates(
        [row], Reviewer(tmp_path), lambda _: (b"scene", crop.tobytes()), color_criterion=WHITE)
    assert calls == len(rows[0]["facts"]) == expected
    assert partial == (expected == 0)
