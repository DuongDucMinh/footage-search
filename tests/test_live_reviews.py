"""Versioned, target-confirmed upper-body image reviews for live evidence."""
from __future__ import annotations

import json
from hashlib import sha256

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from footage_search.live.routes import register_cloud_routes
from footage_search.live.store import LiveConflict, LiveStore
from footage_search.models import Ollama


def make_published_observation(store, *, overlap=False, evidence_id="reviewevidence"):
    session = store.create("school", "G001", "Synthetic camera")
    session_id = session["session_id"]
    crop = b"synthetic target crop, no real person"
    scene = b"synthetic marked scene with target bbox"
    store.commit_segment(session_id, 0, b"synthetic committed video", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    store.publish_observation(session_id, {
        "evidence_id": evidence_id,
        "track_id": "synthetic-track",
        "offset_ms": 2500,
        "caption": "Appearance unclear. No visible garments.",
        "caption_raw": "Appearance unclear. No visible garments.",
        "facts": [],
        "window_seq": 0,
        "crop_jpeg": crop,
        "scene_jpeg": scene,
        "bbox": [0.2, 0.1, 0.6, 0.9],
        "overlap_detected": overlap,
    })
    store.close_window(session_id, 0)
    return session_id, evidence_id, crop, scene


def record_review(store, session_id, evidence_id, crop, *, status="match",
                  target_confirmed=True, scene=None):
    return store.record_upper_body_review(
        session_id,
        evidence_id,
        status,
        "Synthetic classifier observation; no real image or model used.",
        "fixture-upper-body-v1",
        sha256(crop).hexdigest(),
        target_confirmed=target_confirmed,
        scene_sha256=sha256(scene).hexdigest() if scene is not None else None,
    )


def decoded_facts(row):
    facts = row["facts"]
    return json.loads(facts) if isinstance(facts, str) else facts


def test_positive_review_is_versioned_without_rewriting_caption_or_prior_snapshot(tmp_path):
    store = LiveStore(tmp_path, min_free_bytes=0)
    session_id, evidence_id, crop, _scene = make_published_observation(store)
    original_session, old_version, old_rows = store.snapshot(session_id)
    original = old_rows[0]
    original_fields = {key: original[key] for key in
                       ("caption", "caption_raw", "facts", "track_id", "offset_ms")}

    first = record_review(store, session_id, evidence_id, crop)
    retry = record_review(store, session_id, evidence_id, crop)
    latest_session, latest_version, latest_rows = store.snapshot(session_id)
    old_again_session, old_again_version, old_again_rows = store.snapshot_at(session_id, old_version)

    assert first == {"version": old_version + 1, "duplicate": False}
    assert retry == {"version": old_version + 1, "duplicate": True}
    assert latest_version == old_version + 1
    assert latest_session["version"] == old_version + 1
    assert old_again_version == old_version
    assert old_again_session["version"] == original_session["version"]
    assert {key: old_again_rows[0][key] for key in original_fields} == original_fields
    latest = latest_rows[0]
    assert {key: latest[key] for key in original_fields if key != "facts"} == {
        key: value for key, value in original_fields.items() if key != "facts"
    }
    fact_rows = decoded_facts(latest)
    assert any(row.get("relation") == "appearance" and row.get("description") == "shirtless"
               for row in fact_rows)
    assert latest["reviews"]
    assert latest["reviews"][-1]["model"] == "fixture-upper-body-v1"
    assert latest["reviews"][-1]["crop_sha256"] == sha256(crop).hexdigest()
    assert "shirtless" in latest["review_caption"].casefold()

    # The persisted observation remains the original caption/facts record.
    with store.connect() as db:
        persisted = dict(db.execute(
            "SELECT caption,caption_raw,facts,track_id,offset_ms FROM observations WHERE evidence_id=?",
            (evidence_id,),
        ).fetchone())
    assert persisted == original_fields


def test_review_rejects_crop_hash_mismatch_and_unconfirmed_target(tmp_path):
    store = LiveStore(tmp_path, min_free_bytes=0)
    session_id, evidence_id, crop, _scene = make_published_observation(store)
    old_version = store.get(session_id)["version"]

    with pytest.raises(LiveConflict, match="checksum|crop"):
        store.record_upper_body_review(
            session_id, evidence_id, "match", "visible bare upper body", "fixture",
            "0" * 64, target_confirmed=True,
        )
    with pytest.raises(LiveConflict, match="target|confirm"):
        record_review(store, session_id, evidence_id, crop, target_confirmed=False)

    assert store.get(session_id)["version"] == old_version
    _, version, rows = store.snapshot(session_id)
    assert version == old_version
    assert rows[0].get("reviews", []) == []
    assert decoded_facts(rows[0]) == []


def test_overlap_review_requires_matching_scene_hash_and_preserves_target_scope(tmp_path):
    store = LiveStore(tmp_path, min_free_bytes=0)
    session_id, evidence_id, crop, scene = make_published_observation(store, overlap=True)
    old_version = store.get(session_id)["version"]

    with pytest.raises(LiveConflict, match="scene|overlap"):
        record_review(store, session_id, evidence_id, crop, target_confirmed=True)
    with pytest.raises(LiveConflict, match="scene|checksum"):
        store.record_upper_body_review(
            session_id, evidence_id, "match", "synthetic other-person evidence", "fixture",
            sha256(crop).hexdigest(), target_confirmed=True, scene_sha256="0" * 64,
        )

    assert store.get(session_id)["version"] == old_version
    # A review of another overlapping person cannot turn missing target evidence
    # into a shirtless fact or a verified negative for the tracked subject.
    _, version, rows = store.snapshot(session_id)
    assert version == old_version
    assert decoded_facts(rows[0]) == []
    assert rows[0].get("reviews", []) == []

    accepted = record_review(store, session_id, evidence_id, crop,
                             target_confirmed=True, scene=scene)
    assert accepted == {"version": old_version + 1, "duplicate": False}


@pytest.mark.parametrize("status", ["mismatch", "unknown"])
def test_nonpositive_review_is_audited_but_never_becomes_absence_fact(tmp_path, status):
    store = LiveStore(tmp_path, min_free_bytes=0)
    session_id, evidence_id, crop, _scene = make_published_observation(store)
    old_version = store.get(session_id)["version"]

    result = record_review(store, session_id, evidence_id, crop,
                           status=status, target_confirmed=(status == "mismatch"))

    assert result == {"version": old_version + 1, "duplicate": False}
    _, version, rows = store.snapshot(session_id)
    assert version == old_version + 1
    facts = decoded_facts(rows[0])
    assert rows[0]["reviews"][-1]["status"] == status
    if status == "unknown":
        assert facts == []
        assert "review_caption" not in rows[0]
    else:
        assert facts == [{
            "relation": "wearing", "description": "upper-body clothing",
            "excerpt": "Synthetic classifier observation; no real image or model used.",
        }]
        assert rows[0]["review_caption"] == "The person is wearing upper-body clothing."


@pytest.mark.parametrize("status", ["match", "mismatch"])
def test_image_review_without_target_confirmation_is_downgraded_to_unknown(monkeypatch, status):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *_args, **_kwargs: {
        "status": status,
        "target_confirmed": False,
        "reason": "The visible torso could belong to another person.",
    })

    review = model.review_upper_body(b"synthetic marked scene", b"synthetic crop")

    assert review == {
        "status": "unknown",
        "target_confirmed": False,
        "reason": "The visible torso could belong to another person.",
    }


class SearchEngine:
    def parse(self, _query):
        return [("không mặc áo", "shirtless")]

    def evaluate(self, _criteria, _rows):
        raise AssertionError("upper-body review evidence should be handled deterministically")


@pytest.mark.parametrize("method", ["bm25", "exhaustive"])
@pytest.mark.parametrize("representation", ["whole", "chunk"])
def test_reviewed_evidence_matches_only_in_new_pinned_snapshot_and_aliases_same_tracker(
        tmp_path, method, representation):
    store = LiveStore(tmp_path / "cloud", min_free_bytes=0)
    app = FastAPI()
    register_cloud_routes(app, SearchEngine(), tmp_path / "cloud", store=store)
    session_id = store.create("school", "G001", "Synthetic camera")["session_id"]
    crop = b"synthetic target crop, no real person"
    scene = b"synthetic scene with same-sized person detections"
    store.commit_segment(session_id, 0, b"synthetic video segment", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    same_raw_ids = [f"{session_id}:1:1000", f"{session_id}:1:1500"]
    rows = [
        ("review-first", same_raw_ids[0], 1000),
        ("same-track-later", same_raw_ids[1], 2500),
        # A separate legacy ByteTrack ID has the exact same bbox. It must not
        # be merged into the first track based on visual-box similarity.
        ("other-person", f"{session_id}:2:1000", 4000),
    ]
    for evidence_id, track_id, offset_ms in rows:
        store.publish_observation(session_id, {
            "evidence_id": evidence_id,
            "track_id": track_id,
            "offset_ms": offset_ms,
            "caption": "Appearance unclear. No visible garments.",
            "caption_raw": "Appearance unclear. No visible garments.",
            "facts": [],
            "window_seq": 0,
            "crop_jpeg": crop,
            "scene_jpeg": scene,
            "bbox": [0.2, 0.1, 0.6, 0.9],
            "overlap_detected": False,
        })
    store.close_window(session_id, 0)
    old_version = store.get(session_id)["version"]

    with TestClient(app) as client:
        review = client.post(
            f"/internal/live/sessions/{session_id}/evidence/review-first/upper-body-review",
            json={"status": "match", "reason": "Synthetic classifier confirms visible shirtless upper body.",
                  "model": "fixture-upper-body-v1", "crop_sha256": sha256(crop).hexdigest(),
                  "target_confirmed": True},
        )
        assert review.status_code == 200, review.text
        middle_version = review.json()["version"]
        second_review = client.post(
            f"/internal/live/sessions/{session_id}/evidence/same-track-later/upper-body-review",
            json={"status": "match", "reason": "Synthetic classifier confirms visible shirtless upper body.",
                  "model": "fixture-upper-body-v1", "crop_sha256": sha256(crop).hexdigest(),
                  "target_confirmed": True},
        )
        assert second_review.status_code == 200, second_review.text
        new_version = second_review.json()["version"]
        payload = {
            "query": "người không mặc áo", "criteria": [["không mặc áo", "shirtless"]],
            "as_of_ms": 5000, "method": method, "representation": representation,
        }
        old_search = client.post(
            f"/api/live/sessions/{session_id}/search",
            json={**payload, "snapshot_version": old_version},
        )
        middle_search = client.post(
            f"/api/live/sessions/{session_id}/search",
            json={**payload, "snapshot_version": middle_version},
        )
        latest_search = client.post(
            f"/api/live/sessions/{session_id}/search",
            json={**payload, "snapshot_version": new_version},
        )
        evidence = client.get(
            f"/api/live/sessions/{session_id}/evidence/review-first?version={new_version}"
        )

    assert review.json() == {"version": old_version + 1, "duplicate": False}
    assert second_review.json() == {"version": old_version + 2, "duplicate": False}
    assert old_search.status_code == middle_search.status_code == latest_search.status_code == evidence.status_code == 200
    assert old_search.json()["as_of_version"] == old_version
    assert old_search.json()["results"] == []
    assert middle_search.json()["as_of_version"] == middle_version
    assert [row["evidence_id"] for row in middle_search.json()["results"]] == ["review-first"]
    latest = latest_search.json()
    assert latest["as_of_version"] == new_version
    assert [row["evidence_id"] for row in latest["results"]] == ["review-first"]
    assert latest["results"][0]["conditions"] == [{
        "label": "không mặc áo", "status": "match",
        "reason": "Synthetic classifier confirms visible shirtless upper body.",
    }]
    assert latest["results"][0]["track_id"] == f"{session_id}:legacy:1"
    track = evidence.json()["track"]
    assert {row["evidence_id"] for row in track} == {"review-first", "same-track-later"}
    assert all(row["bbox"] == [0.2, 0.1, 0.6, 0.9] for row in track)
