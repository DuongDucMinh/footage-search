"""Synthetic contract checks for the durable live archive store."""
from __future__ import annotations

import hashlib
import json
import time
from threading import Event
from base64 import b64encode

import pytest

from footage_search.live.store import LiveConflict, LiveStore
from footage_search.live.scheduler import CaptionScheduler


def make_session(store: LiveStore):
    return store.create("school", "G001", "Fixture camera")


def test_segment_commit_is_idempotent_and_checksum_verified(tmp_path):
    store = LiveStore(tmp_path)
    session = make_session(store)
    payload = b"synthetic closed segment"
    digest = hashlib.sha256(payload).hexdigest()

    first = store.commit_segment(session["session_id"], 0, payload, 0, 1200, digest)
    retry = store.commit_segment(session["session_id"], 0, payload, 0, 1200, digest)

    assert first == {"seq": 0, "duplicate": False}
    assert retry == {"seq": 0, "duplicate": True}
    assert store.timeline(session["session_id"])[0]["digest"] == digest
    with pytest.raises(ValueError, match="checksum"):
        store.commit_segment(session["session_id"], 1, b"bad", 1200, 2400, digest)


def test_segment_sequence_conflict_does_not_replace_committed_media(tmp_path):
    store = LiveStore(tmp_path)
    session_id = make_session(store)["session_id"]
    store.commit_segment(session_id, 0, b"segment 0", 0, 1000)

    with pytest.raises(LiveConflict):
        store.commit_segment(session_id, 2, b"segment 2", 2000, 3000)
    with pytest.raises(LiveConflict):
        store.commit_segment(session_id, 0, b"different bytes", 0, 1000)

    timeline = store.timeline(session_id)
    assert [segment["seq"] for segment in timeline] == [0]
    status = store.get(session_id)
    assert status["media_uploaded_until_ms"] == 1000
    assert status["published_through_ms"] == 0


def test_failed_segment_flush_does_not_publish_or_expose_partial_media(tmp_path, monkeypatch):
    store = LiveStore(tmp_path)
    session_id = make_session(store)["session_id"]
    target = store.media / session_id / "segment-000000.mp4"

    def fail_fsync(_descriptor):
        raise OSError("synthetic disk flush failure")

    with monkeypatch.context() as patch:
        patch.setattr("footage_search.live.store.os.fsync", fail_fsync)
        with pytest.raises(OSError, match="flush failure"):
            store.commit_segment(session_id, 0, b"synthetic segment", 0, 1000)

    assert store.timeline(session_id) == []
    assert not target.exists()

    restarted = LiveStore(tmp_path)
    assert restarted.timeline(session_id) == []
    retry = restarted.commit_segment(session_id, 0, b"synthetic segment", 0, 1000)
    assert retry["duplicate"] is False
    assert restarted.timeline(session_id)[0]["end_ms"] == 1000


def test_publication_watermark_waits_for_contiguous_closed_windows(tmp_path):
    """Media availability and published analysis are separate watermarks."""
    store = LiveStore(tmp_path)
    session_id = make_session(store)["session_id"]
    store.commit_segment(session_id, 0, b"segment 0", 0, 1000)
    with pytest.raises(LiveConflict, match="timeline gap"):
        store.commit_segment(session_id, 1, b"gap segment", 1500, 2500)
    store.commit_segment(session_id, 1, b"segment 1", 1000, 2000)
    store.open_window(session_id, 0, 0, 1000)
    store.open_window(session_id, 1, 1000, 2000)

    # Completing later work first must not publish past the earlier open window.
    store.close_window(session_id, 1)
    session = store.get(session_id)
    assert session["media_uploaded_until_ms"] == 2000
    assert session["published_through_ms"] == 0

    store.close_window(session_id, 0)

    assert store.get(session_id)["published_through_ms"] == 2000


def test_snapshot_contains_only_observations_from_published_windows(tmp_path):
    store = LiveStore(tmp_path)
    session_id = make_session(store)["session_id"]
    store.commit_segment(session_id, 0, b"segment", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    store.mark_window_pending(session_id, 0)
    store.publish_observation(session_id, {
        "evidence_id": "e-1", "track_id": "t-1", "offset_ms": 1000,
        "caption": "blue jacket", "crop_jpeg": b"crop", "scene_jpeg": b"scene",
        "bbox": [0.1, 0.2, 0.3, 0.8],
    })

    _, version_before_close, rows_before_close = store.snapshot(session_id)
    assert version_before_close == 0
    assert rows_before_close == []

    store.close_window(session_id, 0)
    _, version_after_close, rows_after_close = store.snapshot(session_id)

    assert version_after_close == 1
    assert [row["evidence_id"] for row in rows_after_close] == ["e-1"]
    assert rows_after_close[0]["bbox"] == "[0.1, 0.2, 0.3, 0.8]"


def test_candidate_admission_is_counted_once_when_caption_is_published(tmp_path):
    store = LiveStore(tmp_path)
    session_id = make_session(store)["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    item = {"evidence_id": "onecandidate", "track_id": "track-1", "offset_ms": 1000,
            "window_seq": 0, "bbox": [0.1, 0.2, 0.4, 0.8]}
    crop, scene = b"synthetic crop", b"synthetic scene"
    store.accept_candidate(session_id, item, crop, scene)
    store.publish_observation(session_id, {
        **item, "caption": "synthetic caption", "crop_jpeg": crop, "scene_jpeg": scene,
    })

    with store.connect() as db:
        window = db.execute("SELECT pending,admitted FROM live_windows WHERE session_id=? AND window_seq=0",
                            (session_id,)).fetchone()

    assert window["pending"] == 0
    assert window["admitted"] == 1


def test_delete_is_scoped_and_requires_stopped_session(tmp_path):
    store = LiveStore(tmp_path)
    first = make_session(store)["session_id"]
    second = make_session(store)["session_id"]
    store.commit_segment(first, 0, b"first media", 0, 1000)
    store.commit_segment(second, 0, b"second media", 0, 1000)

    with pytest.raises(LiveConflict, match="stop"):
        store.delete(first)
    store.stop(first)
    store.delete(first)

    assert store.get(first) is None
    assert len(store.timeline(second)) == 1
    assert store.get(second) is not None


def test_cloud_restart_resumes_durable_candidate_before_snapshot_publication(tmp_path):
    store = LiveStore(tmp_path)
    session_id = make_session(store)["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    body = {"evidence_id": "recover1", "track_id": "track1", "offset_ms": 1000,
            "window_seq": 0, "bbox": [0.1, 0.2, 0.4, 0.8],
            "crop_jpeg_b64": b64encode(b"crop bytes").decode(),
            "scene_jpeg_b64": b64encode(b"scene bytes").decode()}
    store.accept_candidate(session_id, body, b"crop bytes", b"scene bytes")

    restarted = LiveStore(tmp_path)
    recovered = restarted.pending_candidates()
    assert len(recovered) == 1
    assert recovered[0]["body"]["evidence_id"] == "recover1"
    assert restarted.snapshot(session_id)[2] == []
    assert restarted.get(session_id)["published_through_ms"] == 0

    completed = Event()

    class RecoveryCaptionModel:
        def caption_variant(self, _image_b64, _style):
            return "A person wearing a red hat."

    scheduler = CaptionScheduler(restarted, RecoveryCaptionModel())
    try:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with restarted.connect() as db:
                pending = db.execute("SELECT COUNT(*) FROM candidate_jobs WHERE session_id=?", (session_id,)).fetchone()[0]
                window = db.execute("SELECT pending FROM live_windows WHERE session_id=? AND window_seq=0", (session_id,)).fetchone()
            if not pending and window and window["pending"] == 0:
                completed.set()
                break
            time.sleep(0.01)
        assert completed.wait(0)
        restarted.close_window(session_id, 0)
        _, version, observations = restarted.snapshot(session_id)
    finally:
        scheduler.close()

    assert version == 1
    assert [item["evidence_id"] for item in observations] == ["recover1"]
    assert restarted.get(session_id)["published_through_ms"] == 5000


def test_scheduler_restart_expires_candidate_for_stopped_partial_session_without_touching_media(tmp_path):
    store = LiveStore(tmp_path / "cloud")
    session_id = make_session(store)["session_id"]
    segment0, segment1 = b"published segment 0", b"pending-window segment 1"
    store.commit_segment(session_id, 0, segment0, 0, 5000)
    store.commit_segment(session_id, 1, segment1, 5000, 10000)
    store.open_window(session_id, 0, 0, 5000)
    store.publish_observation(session_id, {
        "evidence_id": "already-published", "track_id": "track-1", "offset_ms": 1000,
        "window_seq": 0, "caption": "synthetic published caption",
        "crop_jpeg": b"published crop", "scene_jpeg": b"published scene",
        "bbox": [0.1, 0.2, 0.4, 0.8],
    })
    store.close_window(session_id, 0)
    store.open_window(session_id, 1, 5000, 10000)
    store.accept_candidate(session_id, {
        "evidence_id": "queuedatstop", "track_id": "track-1", "offset_ms": 6000,
        "window_seq": 1, "bbox": [0.2, 0.2, 0.5, 0.9],
    }, b"pending crop", b"pending scene")
    store.stop(session_id, partial=True)

    local_spool = tmp_path / "local-spool" / session_id / "raw" / "chunk.webm"
    local_spool.parent.mkdir(parents=True)
    local_spool.write_bytes(b"unacknowledged synthetic raw chunk")
    old_segment_paths = [store.media / session_id / row["path"] for row in store.timeline(session_id)]
    old_segment_bytes = [path.read_bytes() for path in old_segment_paths]
    published_rows = store.snapshot(session_id)[2]
    old_image_paths = [store.media / session_id / published_rows[0][key]
                       for key in ("crop_path", "scene_path")]
    old_image_bytes = [path.read_bytes() for path in old_image_paths]

    restarted = LiveStore(tmp_path / "cloud")

    class NoLateCaptionModel:
        calls = 0

        def caption_variant(self, *_args):
            self.calls += 1
            return "This must not be captioned."

    model = NoLateCaptionModel()
    scheduler = CaptionScheduler(restarted, model)
    scheduler.close()

    with restarted.connect() as db:
        pending = db.execute("SELECT COUNT(*) FROM candidate_jobs WHERE session_id=?", (session_id,)).fetchone()[0]
        window = db.execute("SELECT pending,skipped,skip_reasons FROM live_windows WHERE session_id=? AND window_seq=1",
                             (session_id,)).fetchone()
    snapshot = restarted.snapshot(session_id)
    candidate_paths = [restarted.media / session_id / f"candidate-queuedatstop.{suffix}.jpg"
                       for suffix in ("crop", "scene")]

    assert model.calls == 0
    assert pending == 0
    assert window["pending"] == 0 and window["skipped"] == 1
    assert json.loads(window["skip_reasons"]) == {"recovered_after_stop": 1}
    assert [row["evidence_id"] for row in snapshot[2]] == ["already-published"]
    assert [path.read_bytes() for path in old_segment_paths] == old_segment_bytes
    assert [path.read_bytes() for path in old_image_paths] == old_image_bytes
    assert local_spool.read_bytes() == b"unacknowledged synthetic raw chunk"
    assert all(not path.exists() for path in candidate_paths)
