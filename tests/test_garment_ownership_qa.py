"""Synthetic QA for visual garment ownership reviews and bbox provenance."""
from __future__ import annotations

import json
from hashlib import sha256

import pytest

from footage_search.models import Ollama
from footage_search.garment_review import apply_garment_reviews, fact_key, garment_fact
from footage_search.captions import parse_caption
from footage_search.live.routes import register_cloud_routes
from footage_search.live.store import LiveStore


def test_garment_review_checks_marked_target_and_specific_claim(monkeypatch):
    model = Ollama()
    seen = {}

    def fake_chat(system, prompt, schema, images):
        seen.update(system=system, prompt=prompt, schema=schema, images=images)
        return {
            "status": "match",
            "target_confirmed": True,
            "reason": "The target is visibly wearing a black jacket.",
        }

    monkeypatch.setattr(model, "chat", fake_chat)
    scene, crop = b"synthetic marked scene", b"synthetic target crop"

    review = model.review_garment(scene, crop, "black jacket")

    assert review == {
        "status": "match", "target_confirmed": True,
        "reason": "The target is visibly wearing a black jacket.",
    }
    assert seen["images"] == [scene, crop]
    assert "black jacket" in seen["prompt"]
    assert "hanging on a chair" in seen["prompt"]
    assert "Bare torso does not rule out pants" in seen["prompt"]
    assert seen["schema"]["properties"]["status"]["enum"] == ["match", "mismatch", "unknown"]
    assert seen["schema"]["properties"]["target_confirmed"]["type"] == "boolean"


@pytest.mark.parametrize("status", ["match", "mismatch"])
def test_garment_review_without_target_confirmation_is_unknown(monkeypatch, status):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "status": status,
        "target_confirmed": False,
        "reason": "The black coat belongs to a nearby chair, not the person.",
    })

    review = model.review_garment(
        b"synthetic marked scene", b"synthetic target crop", "black coat",
    )

    assert review == {
        "status": "unknown",
        "target_confirmed": False,
        "reason": "The black coat belongs to a nearby chair, not the person.",
    }


@pytest.mark.parametrize("reason", [
    "The black jacket is hanging on a chair, not being worn.",
    "A dark coat is draped over a seat.",
    "It is unclear whether the person wears this garment.",
    "The black jacket is possibly worn by the target.",
])
def test_positive_garment_label_conflicts_with_uncertain_or_hanging_reason(monkeypatch, reason):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "status": "match", "target_confirmed": True, "reason": reason,
    })

    review = model.review_garment(
        b"synthetic marked scene", b"synthetic crop", "black jacket",
    )

    assert review["status"] == "unknown"
    assert review["target_confirmed"] is True


def test_unknown_garment_review_suppresses_only_the_exact_claimed_fact():
    jacket = {"relation": "wearing", "description": "black jacket", "excerpt": "black jacket"}
    pants = {"relation": "wearing", "description": "black pants", "excerpt": "black pants"}
    held_coat = {"relation": "holding", "description": "black coat", "excerpt": "black coat"}
    facts = [jacket, pants, held_coat]

    effective = apply_garment_reviews(facts, [{
        "fact_key": fact_key(jacket), "status": "unknown",
        "reason": "The jacket may be hanging on a chair.",
    }])

    assert effective == [pants, held_coat]
    assert not any(garment_fact(item) and item["description"] == "black jacket" for item in effective)
    # Suppression means unknown; it does not create a negative wearing fact.
    assert all(item.get("status") != "mismatch" for item in effective)


def test_review_fact_key_isolated_by_relation_and_garment_description():
    worn = {"relation": "wearing", "description": "black coat", "excerpt": "caption wording"}
    held = {"relation": "holding", "description": "black coat", "excerpt": "caption wording"}
    another_item = {"relation": "wearing", "description": "black pants", "excerpt": "caption wording"}

    assert fact_key(worn) == fact_key({**worn, "excerpt": "different quote"})
    assert fact_key(worn) != fact_key(held)
    assert fact_key(worn) != fact_key(another_item)
    assert garment_fact(worn) is True
    assert garment_fact(held) is False


def test_candidate_image_review_is_cached_scoped_and_does_not_mutate_source():
    from footage_search.garment_review import _cache, _cache_lock, verify_candidates

    facts = [
        {"relation": "wearing", "description": "black jacket", "excerpt": "wearing a black jacket"},
        {"relation": "wearing", "description": "black pants", "excerpt": "wearing black pants"},
        {"relation": "wearing", "description": "glasses", "excerpt": "wearing glasses"},
    ]
    rows = [{"evidence_id": "synthetic-review-cache", "caption": "synthetic caption", "facts": facts}]
    before = json.loads(json.dumps(rows))
    scene, crop = b"scene-cache-fixture", b"crop-cache-fixture"

    class ReviewEngine:
        model = "fixture-model-v1"

        def __init__(self):
            self.calls = []

        def review_garment(self, scene_b64, crop_b64, description):
            self.calls.append(description)
            return {"status": "match" if description == "black pants" else "unknown",
                    "target_confirmed": True, "reason": "synthetic outcome"}

    engine = ReviewEngine()
    with _cache_lock:
        _cache.clear()
    loader = lambda _row: (scene, crop)
    try:
        first, calls, incomplete = verify_candidates(rows, engine, loader, limit=5)
        retry, retry_calls, retry_incomplete = verify_candidates(rows, engine, loader, limit=5)
    finally:
        with _cache_lock:
            _cache.clear()

    assert calls == 2 and retry_calls == 0
    assert len(engine.calls) == 2
    assert incomplete is retry_incomplete is False
    assert [fact["description"] for fact in first[0]["facts"]] == ["black pants", "glasses"]
    assert [fact["description"] for fact in retry[0]["facts"]] == ["black pants", "glasses"]
    assert rows == before


def test_candidate_image_review_budget_and_unavailable_images_are_partial_unknowns():
    from footage_search.garment_review import _cache, _cache_lock, verify_candidates

    row_a = {"evidence_id": "synthetic-budget-a", "caption": "wearing black jacket and black pants",
             "facts": [{"relation": "wearing", "description": "black jacket", "excerpt": "black jacket"}]}
    row_b = {"evidence_id": "synthetic-budget-b", "caption": "wearing blue jacket and glasses",
             "facts": [{"relation": "wearing", "description": "blue jacket", "excerpt": "blue jacket"},
                       {"relation": "wearing", "description": "glasses", "excerpt": "glasses"}]}
    rows = [row_a, row_b]

    class ReviewEngine:
        model = "fixture-budget-v1"

        def __init__(self):
            self.calls = []

        def review_garment(self, *_args):
            self.calls.append(True)
            return {"status": "match", "target_confirmed": True, "reason": "synthetic match"}

    engine = ReviewEngine()
    with _cache_lock:
        _cache.clear()
    try:
        limited, calls, incomplete = verify_candidates(
            rows, engine, lambda row: (row["evidence_id"].encode(), b"synthetic-crop"), limit=1)
        unavailable, failed_calls, failed_incomplete = verify_candidates(
            rows, engine, lambda _row: (_ for _ in ()).throw(OSError("synthetic missing image")), limit=5)
    finally:
        with _cache_lock:
            _cache.clear()

    assert calls == 1 and len(engine.calls) == 1 and incomplete is True
    assert [fact["description"] for fact in limited[0]["facts"]] == ["black jacket"]
    assert [fact["description"] for fact in limited[1]["facts"]] == ["glasses"]
    assert failed_calls == 0 and failed_incomplete is True
    assert [fact["description"] for fact in unavailable[0]["facts"]] == []
    assert [fact["description"] for fact in unavailable[1]["facts"]] == ["glasses"]


def test_edge_clipped_narrow_bbox_stays_unknown_but_full_bbox_can_match():
    from footage_search.garment_review import verify_candidates

    facts = [
        {"relation": "wearing", "description": "black jacket", "excerpt": "wearing a black jacket"},
        {"relation": "wearing", "description": "black pants", "excerpt": "wearing black pants"},
        {"relation": "wearing", "description": "glasses", "excerpt": "wearing glasses"},
    ]
    clipped = {"evidence_id": "edge-clipped-fixture", "caption": "synthetic caption",
               "facts": facts, "bbox": [0.882, 0.1, 0.995, 0.9]}
    full = {"evidence_id": "full-target-fixture", "caption": "synthetic caption",
            "facts": facts, "bbox": [0.2, 0.1, 0.7, 0.9]}

    class ReviewEngine:
        model = "fixture-edge-bbox-v1"

        def __init__(self):
            self.calls = []

        def review_garment(self, *_args):
            self.calls.append(True)
            return {"status": "match", "target_confirmed": True,
                    "reason": "synthetic full bbox confirms worn garment"}

    engine = ReviewEngine()
    loader_calls = []

    def loader(row):
        loader_calls.append(row["evidence_id"])
        return b"synthetic marked scene", row["evidence_id"].encode()

    reviewed, calls, incomplete = verify_candidates([clipped, full], engine, loader, limit=4)

    assert calls == 2 and len(engine.calls) == 2
    assert incomplete is True
    # One marked scene/crop load is shared by all garment facts on this row;
    # the clipped row is rejected before any image reads or model calls.
    assert loader_calls == ["full-target-fixture"]
    assert [fact["description"] for fact in reviewed[0]["facts"]] == ["glasses"]
    assert [fact["description"] for fact in reviewed[1]["facts"]] == [
        "black jacket", "black pants", "glasses",
    ]


def test_live_tracking_batches_are_versioned_retry_safe_and_generation_scoped(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from footage_search.live.routes import register_cloud_routes
    from footage_search.live.store import LiveStore

    root = tmp_path / "tracking-cloud"
    store = LiveStore(root, min_free_bytes=0)
    app = FastAPI()
    register_cloud_routes(app, LiveGarmentSearchEngine(), root, store=store)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    generation_a, generation_b = "a" * 32, "b" * 32
    first = {"generation_id": generation_a, "batch_seq": 0, "start_ms": 0,
             "through_ms": 900, "kind": "capture", "final": False,
             "samples": [[0, 7, 1000, 2000, 30000, 60000],
                         [500, 7, 2000, 3000, 31000, 61000],
                         [900, 7, 3000, 4000, 32000, 62000]]}
    second = {"generation_id": generation_a, "batch_seq": 1, "start_ms": 1000,
              "through_ms": 1900, "kind": "capture", "final": False,
              "samples": [[1600, 7, 4000, 5000, 33000, 63000]]}
    empty = {"generation_id": generation_a, "batch_seq": 2, "start_ms": 2000,
             "through_ms": 2100, "kind": "capture", "final": False, "samples": []}
    another_generation = {"generation_id": generation_b, "batch_seq": 0, "start_ms": 0,
                          "through_ms": 500, "kind": "capture", "final": False,
                          "samples": [[500, 7, 40000, 1000, 60000, 50000]]}
    url = f"/internal/live/sessions/{session_id}/track-batches"
    track_a = f"{session_id}:g{generation_a}:7"
    track_b = f"{session_id}:g{generation_b}:7"
    evidence_id = "tracking-snapshot-evidence"
    caption = "The person is wearing a black jacket."
    store.commit_segment(session_id, 0, b"synthetic tracking video", 0, 3000)
    store.open_window(session_id, 0, 0, 3000)
    store.publish_observation(session_id, {
        "evidence_id": evidence_id, "track_id": track_a, "offset_ms": 500,
        "caption": caption, "caption_raw": caption, "caption_style": "free",
        "facts": parse_caption(caption, "free"), "window_seq": 0,
        "crop_jpeg": _synthetic_jpeg((35, 45, 55)),
        "scene_jpeg": _synthetic_jpeg((65, 75, 85)), "bbox": [0.03, 0.05, 0.47, 0.93],
        "overlap_detected": False,
    })
    store.close_window(session_id, 0)

    with TestClient(app) as client:
        empty_snapshot = client.post("/internal/live/snapshots", json={"session_ids": [session_id]})
        accepted = client.post(url, json=first)
        retry = client.post(url, json=first)
        pinned_snapshot = client.post("/internal/live/snapshots", json={"session_ids": [session_id]})
        conflict_body = {**first, "samples": [[0, 7, 1001, 2000, 30000, 60000]]}
        conflict = client.post(url, json=conflict_body)
        sequence_gap = client.post(url, json={**second, "batch_seq": 2})
        next_batch = client.post(url, json=second)
        empty_batch = client.post(url, json=empty)
        other = client.post(url, json=another_generation)
        old_snapshot = client.get(f"/api/live/sessions/{session_id}/tracking",
                                  params={"track_id": track_a, "track_version": 1})
        current = client.get(f"/api/live/sessions/{session_id}/tracking", params={"track_id": track_a})
        other_track = client.get(f"/api/live/sessions/{session_id}/tracking", params={"track_id": track_b})
        time_filter = client.get(f"/api/live/sessions/{session_id}/tracking",
                                 params={"track_id": track_a, "track_version": 2,
                                         "start_ms": 500, "end_ms": 1700})
        evidence = client.get(f"/api/live/sessions/{session_id}/evidence/{evidence_id}", params={
            "version": pinned_snapshot.json()["snapshots"][session_id]["as_of_version"],
            "track_version": 1,
        })
        frozen_search = client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": "áo khoác đen", "criteria": [["áo khoác đen", "black jacket"]],
            "snapshot_version": pinned_snapshot.json()["snapshots"][session_id]["as_of_version"],
            "tracking_snapshots": pinned_snapshot.json()["snapshots"][session_id]["tracking_generations"],
            "as_of_ms": 3000, "method": "exhaustive", "representation": "whole",
        })

    assert empty_snapshot.status_code == 200
    assert empty_snapshot.json()["snapshots"][session_id]["tracking_generations"] == {}
    assert pinned_snapshot.status_code == 200
    pinned_token = pinned_snapshot.json()["snapshots"][session_id]
    assert pinned_token["tracking_generations"][generation_a] == {
        "track_version": 1, "track_through_ms": 900, "kind": "capture", "complete": False,
    }
    assert accepted.status_code == 200
    assert {key: accepted.json()[key] for key in (
        "duplicate", "batch_seq", "track_version", "track_through_ms", "accepted_samples",
    )} == {"duplicate": False, "batch_seq": 0, "track_version": 1,
         "track_through_ms": 900, "accepted_samples": 3}
    assert accepted.json().get("kind", "capture") == "capture"
    assert accepted.json().get("complete") is False
    assert retry.status_code == 200 and retry.json()["duplicate"] is True
    assert conflict.status_code == sequence_gap.status_code == 409
    assert next_batch.status_code == empty_batch.status_code == other.status_code == 200
    assert old_snapshot.json()["track_version"] == 1
    assert old_snapshot.json()["track_through_ms"] == 900
    assert [point["offset_ms"] for point in old_snapshot.json()["samples"]] == [0, 500, 900]
    assert current.json()["track_version"] == 3
    assert current.json()["track_through_ms"] == 2100  # Empty batches advance coverage, never invent boxes.
    assert [point["offset_ms"] for point in current.json()["samples"]] == [0, 500, 900, 1600]
    assert current.json()["max_gap_ms"] == 500
    assert [point["offset_ms"] for point in time_filter.json()["samples"]] == [500, 900, 1600]
    assert [point["offset_ms"] for point in other_track.json()["samples"]] == [500]
    assert other_track.json()["samples"][0]["bbox"][0] > current.json()["samples"][0]["bbox"][0]
    assert evidence.status_code == 200
    assert evidence.json()["track_version"] == 1
    assert evidence.json()["track_generation"] == generation_a
    assert evidence.json()["track_through_ms"] == 900
    assert "track_version=1" in evidence.json()["tracking_url"]
    assert frozen_search.status_code == 200, frozen_search.text
    assert frozen_search.json()["as_of_version"] == pinned_token["as_of_version"]
    assert frozen_search.json()["results"][0]["track_version"] == 1
    assert frozen_search.json()["results"][0]["track_through_ms"] == 900
    assert frozen_search.json()["results"][0]["track_generation"] == generation_a


def test_upload_evidence_exposes_full_track_timeline_and_splits_long_gaps(tmp_path):
    from fastapi.testclient import TestClient
    from footage_search.app import create_app

    app = create_app(tmp_path / "archive", engine=object(), worker=False)
    with TestClient(app) as client:
        store = app.state.store
        clip_id = "synthetic-upload"
        store.add(clip_id, "school", "G001", "synthetic clip", None,
                  "sources/synthetic-upload.mp4")
        with store.connect() as db:
            run_id = db.execute("SELECT run_id FROM runs WHERE clip_id=?", (clip_id,)).fetchone()[0]
        run_dir = store.root / "runs" / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "tracks.json").write_text(json.dumps({"scoped-track": [
            [0, 0.10, 0.10, 0.30, 0.80],
            [250, 0.11, 0.10, 0.31, 0.80],
            [800, 0.12, 0.10, 0.32, 0.80],
            [12000, 0.20, 0.10, 0.40, 0.80],
            [18000, 0.30, 0.10, 0.50, 0.80],
        ]}), encoding="utf-8")
        store.publish(run_id, clip_id, 20000, "partial", "{}", "{}", [{
            "track_id": "scoped-track", "evidence_id": "synthetic-upload-evidence",
            "offset_ms": 800, "caption": "synthetic person evidence",
        }])
        response = client.get(f"/api/evidence/{run_id}/synthetic-upload-evidence")

    assert response.status_code == 200
    payload = response.json()
    assert payload["track_id"] == "scoped-track"
    assert [sample[0] for sample in payload["samples"]] == [0, 250, 800, 12000, 18000]
    assert payload["max_gap_ms"] == 500
    assert payload["intervals"] == [
        {"start_ms": 0, "end_ms": 250},
        {"start_ms": 800, "end_ms": 800},
        {"start_ms": 12000, "end_ms": 12000},
        {"start_ms": 18000, "end_ms": 18000},
    ]


def test_stopped_live_backfill_adds_bbox_anchor_without_rewriting_caption_or_video(tmp_path):
    from footage_search.live.store import LiveStore

    store = LiveStore(tmp_path / "backfill-cloud", min_free_bytes=0)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    evidence_id = "legacy-live-evidence"
    legacy_track_id = f"{session_id}:7:1000"
    caption = "The person is wearing a black jacket and carrying a backpack."
    facts = parse_caption(caption, "free")
    video = b"synthetic original segment bytes"
    store.commit_segment(session_id, 0, video, 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    store.publish_observation(session_id, {
        "evidence_id": evidence_id, "track_id": legacy_track_id, "offset_ms": 2500,
        "caption": caption, "caption_raw": caption, "caption_style": "free", "facts": facts,
        "window_seq": 0, "crop_jpeg": _synthetic_jpeg((10, 20, 30)),
        "scene_jpeg": _synthetic_jpeg((40, 50, 60)), "bbox": [0.1, 0.1, 0.3, 0.9],
        "overlap_detected": False,
    })
    store.close_window(session_id, 0)
    store.stop(session_id)
    session_version = store.get(session_id)["version"]
    video_path = store.media / session_id / "segment-000000.mp4"
    before_digest = sha256(video_path.read_bytes()).hexdigest()
    generation_id = "c" * 32
    store.append_tracking_batch(session_id, generation_id, 0, 2000, 2900,
                                [[2500, 7, 6554, 6554, 19661, 58982]],
                                kind="backfill", final=False)
    backfill = store.append_tracking_batch(session_id, generation_id, 1, 4000, 4800,
                                           [], kind="backfill", final=True)

    mapping = store.create_tracking_backfill_map(session_id, generation_id, [evidence_id])
    retry_mapping = store.create_tracking_backfill_map(session_id, generation_id, [evidence_id])
    linked = store.tracking_samples(session_id, legacy_track_id, evidence_id=evidence_id,
                                    track_version=backfill["track_version"])
    _snapshot, pinned_version, rows = store.snapshot(session_id)
    row = next(item for item in rows if item["evidence_id"] == evidence_id)

    assert backfill["kind"] == "backfill" and backfill["complete"] is True
    assert len(mapping["mapped"]) == 1 and mapping["unmapped"] == []
    assert mapping["mapped"][0]["track_id"] == f"{session_id}:g{generation_id}:7"
    assert retry_mapping["mapped"][0]["duplicate"] is True
    assert linked["anchor"]["evidence_id"] == evidence_id
    assert [item["offset_ms"] for item in linked["samples"]] == [2500]
    assert pinned_version == session_version
    assert row["track_id"] == legacy_track_id and row["caption"] == caption
    assert json.loads(row["facts"]) == facts
    assert sha256(video_path.read_bytes()).hexdigest() == before_digest


def test_backfill_legacy_recheck_requires_unique_nonoverlapping_bbox_anchor(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from footage_search.live.routes import register_cloud_routes
    from footage_search.live.store import LiveStore

    root = tmp_path / "anchor-safety-cloud"
    store = LiveStore(root, min_free_bytes=0)
    app = FastAPI()
    register_cloud_routes(app, LiveGarmentSearchEngine(), root, store=store)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    observations = [
        ("overlap-clear", f"{session_id}:4:1000", [0.1, 0.1, 0.3, 0.9], True, 2500),
        ("overlap-danger", f"{session_id}:8:1000", [0.6, 0.1, 0.8, 0.9], True, 2500),
        ("no-anchor", f"{session_id}:11:1000", [0.4, 0.1, 0.5, 0.9], False, 2500),
        ("low-iou", f"{session_id}:12:1000", [0.1, 0.1, 0.4, 0.9], False, 2500),
        ("outside-tolerance", f"{session_id}:13:1000", [0.1, 0.1, 0.3, 0.9], False, 2801),
        ("ambiguous-anchor", f"{session_id}:14:1000", [0.8, 0.1, 0.95, 0.9], False, 2500),
    ]
    store.commit_segment(session_id, 0, b"synthetic bytes", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    for evidence_id, track_id, bbox, overlap, offset_ms in observations:
        store.publish_observation(session_id, {
            "evidence_id": evidence_id, "track_id": track_id, "offset_ms": offset_ms,
            "caption": "synthetic person", "caption_raw": "synthetic person",
            "caption_style": "free", "facts": [], "window_seq": 0,
            "crop_jpeg": _synthetic_jpeg((10, 20, 30)),
            "scene_jpeg": _synthetic_jpeg((40, 50, 60)), "bbox": bbox,
            "overlap_detected": overlap,
        })
    store.close_window(session_id, 0)
    store.stop(session_id)
    generation_id = "f" * 32
    batch_url = f"/internal/live/sessions/{session_id}/track-batches"
    map_url = f"/internal/live/sessions/{session_id}/tracking-backfill-map"
    sample_a = [2500, 4, 6554, 6554, 19661, 58982]
    sample_b = [2500, 8, 39321, 6554, 52428, 58982]
    sample_b_overlap = [2500, 9, 42598, 13107, 49151, 39321]
    sample_ambiguous_a = [2500, 10, 52428, 6554, 62258, 58982]
    sample_ambiguous_b = [2500, 11, 52428, 6554, 62258, 58982]

    with TestClient(app) as client:
        batch = client.post(batch_url, json={
            "generation_id": generation_id, "batch_seq": 0, "start_ms": 2000,
            "through_ms": 2900, "kind": "backfill", "final": False,
            "samples": [sample_a, sample_b, sample_b_overlap, sample_ambiguous_a, sample_ambiguous_b],
        })
        final = client.post(batch_url, json={
            "generation_id": generation_id, "batch_seq": 1, "start_ms": 4000,
            "through_ms": 4800, "kind": "backfill", "final": True, "samples": [],
        })
        evidence_ids = [item[0] for item in observations]
        default = client.post(map_url, json={"generation_id": generation_id,
                                             "evidence_ids": evidence_ids})
        rechecked = client.post(map_url, json={"generation_id": generation_id,
                                               "evidence_ids": evidence_ids,
                                               "legacy_recheck": True})
        snapshot = client.post("/internal/live/snapshots", json={"session_ids": [session_id]})

    assert batch.status_code == final.status_code == 200
    assert default.status_code == rechecked.status_code == snapshot.status_code == 200
    default_reasons = {item["evidence_id"]: item["reason"] for item in default.json()["unmapped"]}
    assert default_reasons == {"overlap-clear": "overlap_ambiguous",
                               "overlap-danger": "overlap_ambiguous",
                               "no-anchor": "no_bbox_anchor",
                               "low-iou": "no_bbox_anchor",
                               "outside-tolerance": "no_bbox_anchor",
                               "ambiguous-anchor": "ambiguous_bbox_anchor"}
    mapped = {item["evidence_id"]: item for item in rechecked.json()["mapped"]}
    recheck_reasons = {item["evidence_id"]: item["reason"] for item in rechecked.json()["unmapped"]}
    assert mapped["overlap-clear"]["track_id"] == f"{session_id}:g{generation_id}:4"
    assert mapped["overlap-clear"]["provenance"] == "legacy_overlap_unknown_rechecked"
    assert recheck_reasons == {"overlap-danger": "backfill_anchor_overlapping",
                               "no-anchor": "no_bbox_anchor",
                               "low-iou": "no_bbox_anchor",
                               "outside-tolerance": "no_bbox_anchor",
                               "ambiguous-anchor": "ambiguous_bbox_anchor"}
    anchors = snapshot.json()["snapshots"][session_id]["tracking_anchors"]
    assert set(anchors) == {"overlap-clear"}
    assert anchors["overlap-clear"]["provenance"] == "legacy_overlap_unknown_rechecked"


def test_live_backfill_api_requires_complete_revision_and_pins_anchor_snapshot(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from footage_search.live.routes import register_cloud_routes
    from footage_search.live.store import LiveStore

    root = tmp_path / "backfill-api-cloud"
    store = LiveStore(root, min_free_bytes=0)
    app = FastAPI()
    register_cloud_routes(app, LiveGarmentSearchEngine(), root, store=store)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    evidence_id = "legacy-api-evidence"
    legacy_track_id = f"{session_id}:4:2000"
    caption = "The person is wearing a black jacket."
    video = b"synthetic unmodified video bytes"
    store.commit_segment(session_id, 0, video, 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    store.publish_observation(session_id, {
        "evidence_id": evidence_id, "track_id": legacy_track_id, "offset_ms": 2500,
        "caption": caption, "caption_raw": caption, "caption_style": "free",
        "facts": parse_caption(caption, "free"),
        "window_seq": 0, "crop_jpeg": _synthetic_jpeg((20, 30, 40)),
        "scene_jpeg": _synthetic_jpeg((50, 60, 70)), "bbox": [0.1, 0.1, 0.3, 0.9],
        "overlap_detected": False,
    })
    store.close_window(session_id, 0)
    store.stop(session_id)
    generation_id = "d" * 32
    batch_url = f"/internal/live/sessions/{session_id}/track-batches"
    snapshots_url = "/internal/live/snapshots"
    map_url = f"/internal/live/sessions/{session_id}/tracking-backfill-map"
    segment = store.media / session_id / "segment-000000.mp4"
    original_digest = sha256(segment.read_bytes()).hexdigest()
    original_session_version = store.get(session_id)["version"]

    with TestClient(app) as client:
        before = client.post(snapshots_url, json={"session_ids": [session_id]})
        partial = client.post(batch_url, json={
            "generation_id": generation_id, "batch_seq": 0, "start_ms": 2000,
            "through_ms": 2900, "kind": "backfill", "final": False,
            "samples": [[2500, 4, 6554, 6554, 19661, 58982]],
        })
        premature_map = client.post(map_url, json={
            "generation_id": generation_id, "evidence_ids": [evidence_id],
        })
        early_final = client.post(batch_url, json={
            "generation_id": generation_id, "batch_seq": 1, "start_ms": 3000,
            "through_ms": 3100, "kind": "backfill", "final": True, "samples": [],
        })
        middle_batch = client.post(batch_url, json={
            "generation_id": generation_id, "batch_seq": 1, "start_ms": 3000,
            "through_ms": 3900, "kind": "backfill", "final": False, "samples": [],
        })
        complete = client.post(batch_url, json={
            "generation_id": generation_id, "batch_seq": 2, "start_ms": 4000,
            "through_ms": 4800, "kind": "backfill", "final": True, "samples": [],
        })
        after = client.post(snapshots_url, json={"session_ids": [session_id]})
        mapped = client.post(map_url, json={
            "generation_id": generation_id, "evidence_ids": [evidence_id],
        })
        mapped_snapshot = client.post(snapshots_url, json={"session_ids": [session_id]})
        retry = client.post(map_url, json={
            "generation_id": generation_id, "evidence_ids": [evidence_id],
        })
        generation_b = "e" * 32
        later_generation = client.post(batch_url, json={
            "generation_id": generation_b, "batch_seq": 0, "start_ms": 4000,
            "through_ms": 4800, "kind": "backfill", "final": True, "samples": [],
        })
        second_mapping = client.post(map_url, json={
            "generation_id": generation_b, "evidence_ids": [evidence_id],
        })
        latest_snapshot = client.post(snapshots_url, json={"session_ids": [session_id]})
        legacy_track = client.get(f"/api/live/sessions/{session_id}/tracking", params={
            "track_id": legacy_track_id, "evidence_id": evidence_id,
            "track_version": 3,
        })
        detail = client.get(f"/api/live/sessions/{session_id}/evidence/{evidence_id}", params={
            "version": original_session_version, "track_version": 3,
        })
        frozen_search = client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": "áo khoác đen", "criteria": [["áo khoác đen", "black jacket"]],
            "snapshot_version": original_session_version,
            "tracking_snapshots": mapped_snapshot.json()["snapshots"][session_id]["tracking_generations"],
            "tracking_anchors": mapped_snapshot.json()["snapshots"][session_id]["tracking_anchors"],
            "as_of_ms": 5000, "method": "exhaustive", "representation": "whole",
        })

    assert before.status_code == after.status_code == 200
    assert partial.status_code == middle_batch.status_code == complete.status_code == 200, (partial.text, middle_batch.text, complete.text)
    assert before.json()["snapshots"][session_id]["tracking_generations"] == {}
    assert before.json()["snapshots"][session_id]["tracking_anchors"] == {}
    generation_snapshot = after.json()["snapshots"][session_id]["tracking_generations"][generation_id]
    assert generation_snapshot == {
        "track_version": 3, "track_through_ms": 4800,
        "kind": "backfill", "complete": True,
    }
    assert partial.json()["complete"] is False
    assert premature_map.status_code == 409
    assert early_final.status_code == 409
    assert complete.json()["complete"] is True
    assert mapped.status_code == retry.status_code == 200
    assert mapped.json()["mapped"][0]["duplicate"] is False
    assert retry.json()["mapped"][0]["duplicate"] is True
    assert mapped_snapshot.status_code == latest_snapshot.status_code == 200
    pinned_anchors = mapped_snapshot.json()["snapshots"][session_id]["tracking_anchors"]
    assert pinned_anchors[evidence_id]["generation_id"] == generation_id
    assert pinned_anchors[evidence_id]["track_id"] == mapped.json()["mapped"][0]["track_id"]
    assert later_generation.status_code == 200
    assert second_mapping.status_code == 200
    assert second_mapping.json()["unmapped"][0]["reason"] == "already_mapped_to_other_revision"
    assert generation_b in latest_snapshot.json()["snapshots"][session_id]["tracking_generations"]
    assert latest_snapshot.json()["snapshots"][session_id]["tracking_anchors"][evidence_id] == pinned_anchors[evidence_id]
    assert legacy_track.status_code == 200
    assert legacy_track.json()["anchor"]["evidence_id"] == evidence_id
    assert legacy_track.json()["kind"] == "backfill" and legacy_track.json()["complete"] is True
    assert legacy_track.json()["samples"][0]["offset_ms"] == 2500
    assert detail.status_code == 200 and detail.json()["caption"] == caption
    assert detail.json()["source_track_id"] == legacy_track_id
    assert detail.json()["track_generation"] == generation_id
    assert detail.json()["track_version"] == 3
    assert detail.json()["track_anchor"]["evidence_id"] == evidence_id
    assert frozen_search.status_code == 200, frozen_search.text
    assert frozen_search.json()["results"][0]["track_generation"] == generation_id
    assert frozen_search.json()["results"][0]["track_version"] == 3
    assert store.get(session_id)["version"] == original_session_version
    assert sha256(segment.read_bytes()).hexdigest() == original_digest


def test_search_reports_partial_coverage_for_budget_and_missing_garment_images(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from footage_search.live.routes import register_cloud_routes
    from footage_search.live.store import LiveStore

    root = tmp_path / "partial-review-cloud"
    store = LiveStore(root, min_free_bytes=0)
    engine = LiveGarmentSearchEngine()
    app = FastAPI()
    register_cloud_routes(app, engine, root, store=store)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    caption = "The person is wearing a black jacket and glasses."
    store.commit_segment(session_id, 0, b"synthetic video", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    store.publish_observation(session_id, {
        "evidence_id": "partial-review-evidence", "track_id": "partial-review-track",
        "offset_ms": 1500, "caption": caption, "caption_raw": caption,
        "caption_style": "free", "facts": parse_caption(caption, "free"),
        "window_seq": 0, "crop_jpeg": _synthetic_jpeg((25, 35, 45)),
        "scene_jpeg": _synthetic_jpeg((55, 65, 75)), "bbox": [0.2, 0.1, 0.7, 0.9],
        "overlap_detected": False,
    })
    store.close_window(session_id, 0)
    version = store.get(session_id)["version"]

    def query(client, verify_limit):
        return client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": "áo khoác đen", "criteria": [["áo khoác đen", "black jacket"]],
            "snapshot_version": version, "as_of_ms": 5000, "method": "exhaustive",
            "representation": "whole", "verify_limit": verify_limit,
        })

    with TestClient(app) as client:
        budgeted = query(client, 0)
        row = store.snapshot_at(session_id, version)[2][0]
        crop_path = store.media / session_id / row["crop_path"]
        original_crop = crop_path.read_bytes()
        crop_path.unlink()
        try:
            missing_image = query(client, 12)
        finally:
            crop_path.write_bytes(original_crop)

    assert budgeted.status_code == missing_image.status_code == 200
    assert budgeted.json()["unknown"] is True
    assert budgeted.json()["coverage"]["verification_partial"] is True
    assert budgeted.json()["results"] == []
    assert missing_image.json()["unknown"] is True
    assert missing_image.json()["coverage"]["verification_partial"] is True
    assert missing_image.json()["results"] == []
    assert engine.review_calls == []


class LiveGarmentSearchEngine:
    def __init__(self):
        self.review_calls = []

    def review_garment(self, scene_b64, crop_b64, description):
        # Synthetic bytes only; valid images let the live adapter exercise its
        # crop/marked-scene integrity path without loading a vision model.
        import base64
        scene = base64.b64decode(scene_b64)
        crop = base64.b64decode(crop_b64)
        self.review_calls.append((sha256(scene).hexdigest(), sha256(crop).hexdigest(), description))
        return {"status": "match", "target_confirmed": True,
                "reason": "Synthetic fixture confirms the marked target wears this item."}

    def evaluate(self, criteria, rows):
        from footage_search.captions import facts_for_row
        from footage_search.garment_review import garment_fact
        from footage_search.models import grounded

        verdicts = {}
        for row in rows:
            facts = facts_for_row(row)
            decisions = []
            for label, english in criteria:
                tokens = set(english.casefold().split())
                fact = next((item for item in facts
                             if tokens <= set(item["description"].casefold().replace("-", " ").split())), None)
                if fact is None and "clothing" in tokens and "black" in tokens:
                    fact = next((item for item in facts if garment_fact(item)
                                 and item["relation"] == "wearing"
                                 and "black" in item["description"].casefold().split()), None)
                decision = ({"status": "match", "evidence": fact["excerpt"]}
                            if fact else {"status": "unknown", "evidence": ""})
                grounded_result = grounded(label, decision, row["caption"], english, facts=facts)
                decisions.append(grounded_result)
            verdicts[row["evidence_id"]] = decisions
        return verdicts


def _synthetic_jpeg(color):
    import cv2
    import numpy as np
    image = np.zeros((120, 160, 3), dtype=np.uint8)
    image[:] = color
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


@pytest.mark.parametrize("method", ["bm25", "exhaustive"])
@pytest.mark.parametrize("representation", ["whole", "chunk"])
def test_live_garment_review_suppresses_only_claim_new_snapshot_and_keeps_media(
        tmp_path, method, representation):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    root = tmp_path / "cloud"
    store = LiveStore(root, min_free_bytes=0)
    app = FastAPI()
    engine = LiveGarmentSearchEngine()
    register_cloud_routes(app, engine, root, store=store)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    caption = "The person is wearing a black jacket and black pants."
    color_seed = (30 if method == "bm25" else 90) + (0 if representation == "whole" else 1)
    crop = _synthetic_jpeg((color_seed, 40, 60))
    scene = _synthetic_jpeg((60, 40, color_seed))
    video = b"synthetic committed video bytes"
    store.commit_segment(session_id, 0, video, 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    store.publish_observation(session_id, {
        "evidence_id": "ownershipevidence", "track_id": "ownershiptrack", "offset_ms": 2500,
        "caption": caption, "caption_raw": caption, "caption_style": "free",
        "facts": parse_caption(caption, "free"), "window_seq": 0,
        "crop_jpeg": crop, "scene_jpeg": scene, "bbox": [0.2, 0.1, 0.7, 0.9],
        "overlap_detected": False,
    })
    store.close_window(session_id, 0)
    original_version = store.get(session_id)["version"]
    original_video_digest = sha256((store.media / session_id / "segment-000000.mp4").read_bytes()).hexdigest()
    black_jacket = next(f for f in parse_caption(caption, "free") if f["description"] == "a black jacket")

    def query(client, question, criteria, version):
        if isinstance(criteria[0], str):
            criteria = [criteria]
        return client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": question, "criteria": criteria, "snapshot_version": version,
            "as_of_ms": 5000, "method": method, "representation": representation,
        })

    with TestClient(app) as client:
        old_jacket = query(client, "áo khoác đen", ("áo khoác đen", "black jacket"), original_version)
        old_both = query(client, "áo khoác đen và quần đen",
                         [("áo khoác đen", "black jacket"), ("quần đen", "black pants")],
                         original_version)
        mismatch_hash = client.post(
            f"/internal/live/sessions/{session_id}/evidence/ownershipevidence/garment-review",
            json={"fact_key": fact_key(black_jacket), "status": "unknown",
                  "reason": "The jacket could be hanging on a chair.", "model": "fixture-garment-v1",
                  "crop_sha256": "0" * 64, "scene_sha256": sha256(scene).hexdigest()},
        )
        review = client.post(
            f"/internal/live/sessions/{session_id}/evidence/ownershipevidence/garment-review",
            json={"fact_key": fact_key(black_jacket), "status": "unknown",
                  "reason": "The jacket could be hanging on a chair.", "model": "fixture-garment-v1",
                  "crop_sha256": sha256(crop).hexdigest(), "scene_sha256": sha256(scene).hexdigest()},
        )
        retry = client.post(
            f"/internal/live/sessions/{session_id}/evidence/ownershipevidence/garment-review",
            json={"fact_key": fact_key(black_jacket), "status": "unknown",
                  "reason": "The jacket could be hanging on a chair.", "model": "fixture-garment-v1",
                  "crop_sha256": sha256(crop).hexdigest(), "scene_sha256": sha256(scene).hexdigest()},
        )
        new_version = review.json()["version"] if review.status_code == 200 else original_version
        old_jacket_after = query(client, "áo khoác đen", ("áo khoác đen", "black jacket"), original_version)
        current_jacket = query(client, "áo khoác đen", ("áo khoác đen", "black jacket"), new_version)
        current_both = query(client, "áo khoác đen và quần đen",
                             [("áo khoác đen", "black jacket"), ("quần đen", "black pants")],
                             new_version)
        current_black_pants = query(client, "quần đen", ("quần đen", "black pants"), new_version)

    assert old_jacket.status_code == 200 and [row["evidence_id"] for row in old_jacket.json()["results"]] == ["ownershipevidence"]
    assert old_both.status_code == 200 and [row["evidence_id"] for row in old_both.json()["results"]] == ["ownershipevidence"]
    assert mismatch_hash.status_code == 409
    assert review.status_code == retry.status_code == 200
    assert review.json() == {"version": original_version + 1, "duplicate": False}
    assert retry.json() == {"version": original_version + 1, "duplicate": True}
    assert old_jacket_after.json()["as_of_version"] == original_version
    assert [row["evidence_id"] for row in old_jacket_after.json()["results"]] == ["ownershipevidence"]
    assert current_jacket.json()["as_of_version"] == original_version + 1
    assert current_jacket.json()["results"] == []
    assert current_both.json()["as_of_version"] == original_version + 1
    combined = current_both.json()["results"]
    assert len(combined) == 1
    combined_conditions = {item["label"]: item for item in combined[0]["conditions"]}
    assert combined_conditions["áo khoác đen"]["status"] == "unknown"
    assert combined_conditions["quần đen"]["status"] == "match"
    # Suppressing an unverified jacket must preserve independent pants evidence.
    assert [row["evidence_id"] for row in current_black_pants.json()["results"]] == ["ownershipevidence"]
    assert "black pants" in current_black_pants.json()["results"][0]["conditions"][0]["reason"]
    # The new search path verifies only through this synthetic engine and the
    # exact, content-addressed images associated with each row.
    assert engine.review_calls
    assert sha256((store.media / session_id / "segment-000000.mp4").read_bytes()).hexdigest() == original_video_digest
