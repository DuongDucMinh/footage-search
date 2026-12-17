"""HTTP contract tests for the cloud live archive profile; all media is synthetic."""
from __future__ import annotations

import json
from base64 import b64encode
from hashlib import sha256
import os
import time
from threading import Event

from fastapi import FastAPI
from fastapi.testclient import TestClient
from imageio_ffmpeg import get_ffmpeg_exe

from footage_search.live.routes import register_cloud_routes
from footage_search.live.store import LiveStore
from footage_search.live.scheduler import CaptionScheduler
from fixture_data import FULL, FixtureEngine, seed


class SnapshotRaceEngine:
    """Publish N+1 during parse; the in-flight query must stay on N."""

    def __init__(self, store, session_id):
        self.store = store
        self.session_id = session_id
        self.did_publish = False

    def parse(self, query):
        if not self.did_publish:
            self.did_publish = True
            self.store.close_window(self.session_id, 1)
        return [(query, query)]

    def evaluate(self, criteria, rows):
        return {
            row["evidence_id"]: [
                {"label": label, "status": "match" if label in row["caption"] else "unknown", "reason": None}
                for label, _ in criteria
            ]
            for row in rows
        }


def app_with_live(tmp_path, model, scheduler=None, store=None):
    app = FastAPI()
    store = store or LiveStore(tmp_path)
    register_cloud_routes(app, model, tmp_path, store=store, scheduler=scheduler)
    return app, store


def add_observation(store, session_id, *, window_seq, evidence_id, offset_ms, caption):
    store.open_window(session_id, window_seq, window_seq * 5000, (window_seq + 1) * 5000)
    store.mark_window_pending(session_id, window_seq)
    store.publish_observation(session_id, {
        "evidence_id": evidence_id,
        "track_id": "track-1",
        "offset_ms": offset_ms,
        "caption": caption,
        "caption_raw": caption,
        "crop_jpeg": b"synthetic crop bytes",
        "scene_jpeg": b"synthetic scene bytes",
        "bbox": [0.1, 0.2, 0.4, 0.9],
        "window_seq": window_seq,
        "overlap_detected": False,
    })


def test_preview_matches_require_one_completed_unambiguous_observation(tmp_path):
    app, store = app_with_live(tmp_path / "cloud", FixtureEngine())
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"synthetic media", 0, 5000)
    add_observation(store, session_id, window_seq=0, evidence_id="red", offset_ms=1000,
                    caption="A person wearing a red shirt.")
    add_observation(store, session_id, window_seq=0, evidence_id="bag", offset_ms=2000,
                    caption="A person carrying a black bag.")
    with TestClient(app) as client:
        prefix = f"/api/live/sessions/{session_id}"
        parsed = client.post(f"{prefix}/preview-query", json={"query":"red shirt, black bag"})
        assert parsed.status_code == 200
        features_only = client.post(f"{prefix}/preview-matches", json={"criteria":[],"since_ms":0})
        assert features_only.status_code == 200
        assert features_only.json()["matches"] == []
        people = features_only.json()["people"]
        assert [person["evidence_id"] for person in people] == ["bag"]
        assert people[0]["features"] == [{"relation":"carrying","description":"a black bag"}]
        split = client.post(f"{prefix}/preview-matches", json={"criteria":parsed.json()["criteria"],"since_ms":0})
        assert split.status_code == 200
        assert split.json()["matches"] == []

        add_observation(store, session_id, window_seq=0, evidence_id="both", offset_ms=3000,
                        caption="A person wearing a red shirt and carrying a black bag.")
        single = client.post(f"{prefix}/preview-matches", json={"criteria":parsed.json()["criteria"],"since_ms":0})
        assert [item["evidence_id"] for item in single.json()["matches"]] == ["both"]
        assert single.json()["matches"][0]["provisional"] is True
        assert {fact["description"] for fact in single.json()["people"][0]["features"]} == {"a red shirt", "a black bag"}

        old_caption = client.post(f"{prefix}/preview-matches", json={
            "criteria":parsed.json()["criteria"],"since_ms":15000,"track_ids":["track-1"]})
        assert old_caption.status_code == 200
        assert old_caption.json()["matches"] == []
        assert old_caption.json()["people"][0]["evidence_id"] == "both"

        with store.connect() as db:
            db.execute("UPDATE observations SET overlap_detected=1 WHERE evidence_id='both'")
        ambiguous = client.post(f"{prefix}/preview-matches", json={"criteria":parsed.json()["criteria"],"since_ms":0})
        assert ambiguous.json()["matches"] == []
        assert ambiguous.json()["people"][0]["overlap_ambiguous"] is True


def synthetic_mp4_segment(path, color):
    import subprocess
    subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", f"color=c={color}:size=160x120:rate=15:duration=2",
        "-an", "-c:v", "libx264", "-preset", "ultrafast", "-g", "30",
        "-keyint_min", "30", "-sc_threshold", "0", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(path)], check=True, timeout=20)
    return path.read_bytes()


def decoded_rgb_at(path, offset_seconds):
    import subprocess
    result = subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
        "-ss", str(offset_seconds), "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
        "-pix_fmt", "rgb24", "pipe:1"], capture_output=True, check=True, timeout=15)
    assert len(result.stdout) == 160 * 120 * 3
    channels = [sum(result.stdout[index::3]) / (160 * 120) for index in range(3)]
    return channels


def test_single_video_snapshot_is_immutable_seekable_and_covers_cross_segment_timeline(tmp_path):
    store = LiveStore(tmp_path / "cloud")
    session = store.create("school", "G001")
    session_id = session["session_id"]
    app, _ = app_with_live(tmp_path / "cloud", FixtureEngine(), store=store)
    colors = ("red", "lime", "blue")
    with TestClient(app) as client:
        for seq, color in enumerate(colors):
            source = tmp_path / f"segment-{seq}.mp4"
            data = synthetic_mp4_segment(source, color)
            response = client.put(
                f"/api/live/sessions/{session_id}/segments/{seq}?start_ms={seq * 2000}&end_ms={(seq + 1) * 2000}",
                content=data)
            assert response.status_code == 200, response.text

        manifest = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=6000")
        assert manifest.status_code == 200, manifest.text
        invalid_cutoff = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=5500")
        assert invalid_cutoff.status_code == 409
        pinned = manifest.json()
        assert pinned["through_ms"] == 6000
        assert pinned["url"] == f"/api/live/sessions/{session_id}/video?through_ms=6000"
        video_path = store.media / session_id / "playback-cache" / f"{pinned['media_version']}.mp4"
        first_range = client.get(pinned["url"], headers={"Range": "bytes=0-127"})
        later_range = client.get(pinned["url"], headers={"Range": "bytes=-128"})
        assert first_range.status_code == 206
        assert later_range.status_code == 206
        assert first_range.headers["etag"] == pinned["etag"]
        assert first_range.headers["content-range"].startswith("bytes 0-127/")
        assert later_range.headers["content-range"].startswith("bytes ")
        cache_files = list((store.media / session_id / "playback-cache").glob("*.mp4"))
        assert cache_files == [video_path]
        assert not list((store.media / session_id / "playback-cache").glob(".lease-*"))

    samples = [decoded_rgb_at(video_path, offset) for offset in (0.5, 2.5, 4.5, 5.5)]
    assert samples[0][0] > samples[0][1] * 1.8
    assert samples[1][1] > max(samples[1][0], samples[1][2]) * 1.5
    assert samples[2][2] > samples[2][0] * 1.8
    assert samples[3][2] > samples[3][0] * 1.8


def test_playback_snapshot_reports_missing_committed_segment_without_fabricating_media(tmp_path):
    store = LiveStore(tmp_path / "cloud")
    session = store.create("school", "G001")
    session_id = session["session_id"]
    data = synthetic_mp4_segment(tmp_path / "segment.mp4", "red")
    store.commit_segment(session_id, 0, data, 0, 2000)
    (store.media / session_id / "segment-000000.mp4").unlink()
    app, _ = app_with_live(tmp_path / "cloud", FixtureEngine(), store=store)
    with TestClient(app) as client:
        response = client.get(f"/api/live/sessions/{session_id}/video?through_ms=2000")
    assert response.status_code == 503
    assert "missing" in response.json()["detail"].lower()
    assert not list((store.media / session_id / "playback-cache").glob("*.mp4"))


def test_ongoing_session_keeps_old_playback_url_pinned_as_new_segments_arrive(tmp_path):
    store = LiveStore(tmp_path / "cloud")
    session = store.create("school", "G001")
    session_id = session["session_id"]
    app, _ = app_with_live(tmp_path / "cloud", FixtureEngine(), store=store)
    with TestClient(app) as client:
        for seq, color in enumerate(("red", "lime")):
            segment = synthetic_mp4_segment(tmp_path / f"ongoing-{seq}.mp4", color)
            store.commit_segment(session_id, seq, segment, seq * 2000, (seq + 1) * 2000)
            if seq == 0:
                old_snapshot = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=2000").json()
        new_snapshot = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=4000").json()
        old_playback = client.get(old_snapshot["url"])
        new_playback = client.get(new_snapshot["url"])
    assert old_snapshot["through_ms"] == 2000
    assert new_snapshot["through_ms"] == 4000
    assert old_snapshot["media_version"] != new_snapshot["media_version"]
    assert old_playback.status_code == new_playback.status_code == 200
    assert old_playback.headers["etag"] == old_snapshot["etag"]
    assert new_playback.headers["etag"] == new_snapshot["etag"]
    assert len(old_playback.content) < len(new_playback.content)
    assert decoded_rgb_at(store.media / session_id / "playback-cache" / f"{old_snapshot['media_version']}.mp4", 1.5)[0] > 180


def test_inactive_playback_cache_is_evicted_and_old_prefix_can_be_rebuilt(tmp_path):
    store = LiveStore(tmp_path / "cloud")
    session = store.create("school", "G001")
    session_id = session["session_id"]
    app, _ = app_with_live(tmp_path / "cloud", FixtureEngine(), store=store)
    cache_dir = store.media / session_id / "playback-cache"
    with TestClient(app) as client:
        first = synthetic_mp4_segment(tmp_path / "cache-0.mp4", "red")
        store.commit_segment(session_id, 0, first, 0, 2000)
        old_manifest = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=2000").json()
        old_path = cache_dir / f"{old_manifest['media_version']}.mp4"
        lease = app.state.live_playback.prepare(session_id, 2000, lease=True)
        assert lease.path == old_path and lease.lease_path.is_file()

        second = synthetic_mp4_segment(tmp_path / "cache-1.mp4", "lime")
        store.commit_segment(session_id, 1, second, 2000, 4000)
        old_time = time.time() - 600
        os.utime(old_path, (old_time, old_time))
        newer = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=4000")
        assert newer.status_code == 200, newer.text
        assert old_path.exists(), "a snapshot with an active response lease must not be evicted"

        lease.release()
        os.utime(old_path, (old_time, old_time))
        # A subsequent cache lookup evicts the now-inactive old derivative.
        client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=4000")
        assert not old_path.exists()

        rebuilt = client.get(f"/api/live/sessions/{session_id}/video/manifest?through_ms=2000")
        assert rebuilt.status_code == 200, rebuilt.text
        assert rebuilt.json()["media_version"] == old_manifest["media_version"]
        assert old_path.is_file()
        assert (store.media / session_id / "segment-000000.mp4").is_file()


def test_live_search_pins_snapshot_before_parse_while_next_version_publishes(tmp_path):
    store = LiveStore(tmp_path)
    session = store.create("school", "G001", "Fixture camera")
    session_id = session["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment 0", 0, 5000)
    store.commit_segment(session_id, 1, b"synthetic segment 1", 5000, 10000)
    add_observation(store, session_id, window_seq=0, evidence_id="e-N", offset_ms=1000,
                    caption=json.dumps({"blue jacket": "match"}))
    store.close_window(session_id, 0)
    add_observation(store, session_id, window_seq=1, evidence_id="e-N1", offset_ms=6000,
                    caption=json.dumps({"blue jacket": "match"}))

    model = SnapshotRaceEngine(store, session_id)
    app, _ = app_with_live(tmp_path, model)
    with TestClient(app) as client:
        response = client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": "blue jacket", "method": "exhaustive",
        })

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["as_of_version"] == 1
    assert result["as_of_ms"] == 5000
    assert [item["evidence_id"] for item in result["results"]] == ["e-N"]
    assert store.get(session_id)["version"] == 2
    assert store.get(session_id)["published_through_ms"] == 10000


def test_segment_route_checks_checksum_before_durable_commit_and_is_idempotent(tmp_path):
    app, store = app_with_live(tmp_path, SnapshotRaceEngine(None, ""))
    session = store.create("school", "G001")
    session_id = session["session_id"]
    target = f"/api/live/sessions/{session_id}/segments/0"
    payload = b"synthetic closed mp4 segment"
    digest = sha256(payload).hexdigest()

    with TestClient(app) as client:
        bad = client.put(target + "?start_ms=0&end_ms=5000", content=payload,
                         headers={"x-content-sha256": "0" * 64})
        assert bad.status_code == 422
        assert client.get(f"/api/live/sessions/{session_id}/timeline").json() == []
        assert not (store.media / session_id / "segment-000000.mp4").exists()

        first = client.put(target + "?start_ms=0&end_ms=5000", content=payload,
                           headers={"x-content-sha256": digest})
        retry = client.put(target + "?start_ms=0&end_ms=5000", content=payload,
                           headers={"x-content-sha256": digest})
        conflict = client.put(target + "?start_ms=0&end_ms=5000", content=b"different",
                              headers={"x-content-sha256": sha256(b"different").hexdigest()})
        media = client.get(f"/api/live/sessions/{session_id}/segments/0")

    assert first.status_code == retry.status_code == 200
    assert first.json()["duplicate"] is False
    assert retry.json()["duplicate"] is True
    assert conflict.status_code == 409
    assert media.status_code == 200 and media.content == payload
    assert len(store.timeline(session_id)) == 1


def test_create_session_validates_recorded_at_timezone_and_preserves_unknown_catalog_time(tmp_path):
    app, store = app_with_live(tmp_path / "cloud", FixtureEngine())
    with TestClient(app) as client:
        naive = client.post("/api/live/sessions", json={
            "area": "school", "camera": "G001", "recorded_at": "2026-12-09T09:00:00",
        })
        malformed = client.post("/api/live/sessions", json={
            "area": "school", "camera": "G001", "recorded_at": "not-a-datetime+07:00",
        })
        aware_value = "2026-12-09T09:00:00+07:00"
        aware = client.post("/api/live/sessions", json={
            "area": "school", "camera": "G001", "recorded_at": aware_value,
        })
        unknown = client.post("/api/live/sessions", json={"area": "school", "camera": "G002"})
        assert aware.status_code == 201, aware.text
        assert unknown.status_code == 201, unknown.text
        aware_id, unknown_id = aware.json()["session_id"], unknown.json()["session_id"]
        rows = {row["session_id"]: row for row in client.get("/api/live/sessions").json()}

    assert naive.status_code == 422
    assert malformed.status_code == 422
    assert rows[aware_id]["recorded_at"] == aware_value
    assert rows[unknown_id]["recorded_at"] is None
    # `started_at` remains an operational timestamp and must not replace the
    # unknown media recording time in catalog metadata, including after restart.
    assert rows[unknown_id]["started_at"]

    restarted_store = LiveStore(tmp_path / "cloud")
    restarted_app, _ = app_with_live(tmp_path / "cloud", FixtureEngine(), store=restarted_store)
    with TestClient(restarted_app) as restarted_client:
        restarted_rows = {row["session_id"]: row
                          for row in restarted_client.get("/api/live/sessions").json()}
    assert restarted_rows[aware_id]["recorded_at"] == aware_value
    assert restarted_rows[unknown_id]["recorded_at"] is None


def test_cloud_free_space_guard_rejects_segment_without_touching_existing_media(tmp_path):
    from types import SimpleNamespace

    free = {"bytes": 1000}
    store = LiveStore(tmp_path, min_free_bytes=100,
                      disk_usage=lambda _path: SimpleNamespace(free=free["bytes"]))
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"committed segment", 0, 5000)
    app, _ = app_with_live(tmp_path, SnapshotRaceEngine(None, ""), store=store)
    existing = store.media / session_id / "segment-000000.mp4"
    free["bytes"] = 103

    with TestClient(app) as client:
        response = client.put(f"/api/live/sessions/{session_id}/segments/1?start_ms=5000&end_ms=10000",
                              content=b"new segment")

    assert response.status_code == 507
    assert store.timeline(session_id)[0]["seq"] == 0
    assert existing.read_bytes() == b"committed segment"
    assert not (store.media / session_id / "segment-000001.mp4").exists()
    assert not (store.media / session_id / "segment-000001.mp4.tmp").exists()


def test_evidence_at_segment_boundary_keeps_bbox_and_seek_mapping(tmp_path):
    app, store = app_with_live(tmp_path, SnapshotRaceEngine(None, ""))
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"segment 0", 0, 5000)
    store.commit_segment(session_id, 1, b"segment 1", 5000, 10000)
    store.open_window(session_id, 1, 5000, 10000)
    store.mark_window_pending(session_id, 1)
    store.publish_observation(session_id, {
        "evidence_id": "edgeevidence", "track_id": "track7", "offset_ms": 5000,
        "window_seq": 1, "segment_seq": 1, "caption": "blue jacket",
        "crop_jpeg": b"synthetic crop", "scene_jpeg": b"synthetic scene",
        "bbox": [0.125, 0.25, 0.75, 0.875], "overlap_detected": False,
    })
    store.close_window(session_id, 1)
    store.open_window(session_id, 0, 0, 5000)
    store.close_window(session_id, 0)

    with TestClient(app) as client:
        response = client.get(f"/api/live/sessions/{session_id}/evidence/edgeevidence?version=2")
        crop = client.get(f"/api/live/sessions/{session_id}/images/edgeevidence/crop")
        scene = client.get(f"/api/live/sessions/{session_id}/images/edgeevidence/scene")

    assert response.status_code == 200
    evidence = response.json()
    assert evidence["offset_ms"] == 5000
    assert evidence["segment_start_ms"] == 5000
    assert evidence["seek_ms"] == 0
    assert evidence["segment_url"].endswith("/segments/1")
    assert evidence["full_video_url"] == f"/api/live/sessions/{session_id}/video?through_ms=10000"
    assert evidence["video_through_ms"] == 10000
    assert evidence["track"] == [{"offset_ms": 5000, "bbox": [0.125, 0.25, 0.75, 0.875],
                                  "evidence_id": "edgeevidence"}]
    assert crop.content == b"synthetic crop"
    assert scene.content == b"synthetic scene"


def test_live_search_does_not_combine_different_attributes_across_track_times(tmp_path):
    app, store = app_with_live(tmp_path, FixtureEngine())
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"segment", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    for evidence_id, offset_ms, states in (
        ("evidence1", 1000, {"red shirt": "match", "blue backpack": "unknown"}),
        ("evidence2", 3000, {"red shirt": "unknown", "blue backpack": "match"}),
    ):
        store.mark_window_pending(session_id, 0)
        store.publish_observation(session_id, {
            "evidence_id": evidence_id, "track_id": "same-track", "offset_ms": offset_ms,
            "window_seq": 0, "caption": json.dumps(states), "crop_jpeg": b"crop",
            "scene_jpeg": b"scene", "bbox": [0.1, 0.2, 0.4, 0.8],
            "overlap_detected": False,
        })
    store.close_window(session_id, 0)

    with TestClient(app) as client:
        response = client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": "red shirt, blue backpack", "method": "exhaustive",
        })

    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert len(results) == 1
    assert results[0]["matched_count"] == 1
    assert results[0]["condition_count"] == 2
    assert [condition["status"] for condition in results[0]["conditions"]].count("unknown") == 1
    assert response.json()["unknown"] is True


def test_internal_candidate_cannot_publish_without_committed_evidence_media(tmp_path):
    app, store = app_with_live(tmp_path, SnapshotRaceEngine(None, ""))
    session = store.create("school", "G001")
    session_id = session["session_id"]
    body = {
        "evidence_id": "orphan", "track_id": "track-1", "offset_ms": 1000,
        "window_seq": 0, "window_start_ms": 0, "window_end_ms": 5000,
        "bbox": [0.1, 0.2, 0.4, 0.9],
        "crop_jpeg_b64": "Y3JvcA==", "scene_jpeg_b64": "c2NlbmU=",
    }

    with TestClient(app) as client:
        response = client.post(f"/internal/live/sessions/{session_id}/observations", json=body)
        snapshot = store.snapshot(session_id)

    # The scheduler must eventually terminate this orphan as skipped, not index it.
    assert response.status_code == 202
    assert response.json()["accepted"] is True
    assert snapshot[1] == 0 and snapshot[2] == []
    assert store.get(session_id)["published_through_ms"] == 0
    app.state.live_caption_scheduler.close()


def test_unavailable_live_backend_does_not_block_archive_upload_or_search(tmp_path):
    from footage_search.app import create_app

    app = create_app(tmp_path, FixtureEngine(), worker=False,
                     live_backend="http://127.0.0.1:1")
    with TestClient(app) as client:
        seed(client.app.state.store)
        config = client.get("/api/live/config")
        uploaded = client.post("/api/clips", data={"area": "school", "camera": "G001"},
                               files={"file": ("synthetic.mp4", b"synthetic upload bytes", "video/mp4")})
        result = client.post("/api/search", json={
            "area": "school", "camera": "G639", "query": FULL, "method": "exhaustive",
        })

    assert config.status_code == 200
    assert config.json()["available"] is False
    assert uploaded.status_code == 202
    assert uploaded.json()["status"] == "queued"
    assert (tmp_path / "sources" / f"{uploaded.json()['clip_id']}.mp4").read_bytes() == b"synthetic upload bytes"
    assert result.status_code == 200
    assert [item["evidence_id"] for item in result.json()["results"]] == ["a", "d2"]


def test_archive_upload_queue_worker_publish_and_search_when_live_backend_is_down(tmp_path, monkeypatch):
    from footage_search.app import create_app

    def synthetic_worker_process(store, _model, job, _stopped):
        facts = {label: "match" for label in FULL.split(", ")}
        run_dir = store.root / "runs" / job["run_id"]
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "tracks.json").write_text(
            json.dumps({"synthetic-track": [[1000, 0.1, 0.1, 0.3, 0.9]]}), encoding="utf-8")
        store.publish(job["run_id"], job["clip_id"], 2000, "full", "{}", "{}", [{
            "track_id": "synthetic-track", "evidence_id": "archive-evidence",
            "offset_ms": 1000, "caption": json.dumps(facts),
        }])

    # Keep the real archive worker loop: upload queue, claim, and publish remain
    # exercised; only expensive decoding/model processing is replaced.
    monkeypatch.setattr("footage_search.worker.process", synthetic_worker_process)
    app = create_app(tmp_path, FixtureEngine(), worker=True,
                     live_backend="http://127.0.0.1:1")

    with TestClient(app) as client:
        unavailable = client.get("/api/live/config")
        uploaded = client.post("/api/clips", data={"area": "school", "camera": "G001"},
                               files={"file": ("synthetic.mp4", b"synthetic archive input", "video/mp4")})
        assert uploaded.status_code == 202
        clip_id = uploaded.json()["clip_id"]
        deadline = time.monotonic() + 3
        rows = []
        while time.monotonic() < deadline:
            rows = client.get("/api/clips").json()
            row = next((item for item in rows if item["clip_id"] == clip_id), None)
            if row and row["status"] == "ready":
                break
            time.sleep(0.02)
        result = client.post("/api/search", json={
            "area": "school", "camera": "G001", "query": FULL, "method": "exhaustive",
        })

    assert unavailable.status_code == 200 and unavailable.json()["available"] is False
    assert row is not None and row["status"] == "ready"
    assert result.status_code == 200, result.text
    assert [item["evidence_id"] for item in result.json()["results"]] == ["archive-evidence"]


def test_spool_initialization_oserror_leaves_archive_app_usable(tmp_path, monkeypatch):
    from footage_search.app import create_app

    def fail_spool_init(*_args, **_kwargs):
        raise OSError("synthetic spool mount failure")

    monkeypatch.setattr("footage_search.live.local.LocalCapture", fail_spool_init)
    app = create_app(tmp_path, FixtureEngine(), worker=False,
                     live_backend="http://127.0.0.1:1")

    with TestClient(app) as client:
        seed(client.app.state.store)
        config = client.get("/api/live/config")
        uploaded = client.post("/api/clips", data={"area": "school", "camera": "G001"},
                               files={"file": ("synthetic.mp4", b"synthetic upload", "video/mp4")})
        search = client.post("/api/search", json={
            "area": "school", "camera": "G639", "query": FULL, "method": "exhaustive",
        })

    assert config.status_code == 200 and config.json()["available"] is False
    assert uploaded.status_code == 202
    assert search.status_code == 200
    assert [item["evidence_id"] for item in search.json()["results"]] == ["a", "d2"]


def test_caption_admission_is_bounded_and_keeps_only_newest_candidate_per_track(tmp_path):
    store = LiveStore(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment", 0, 5000)
    store.commit_segment(session_id, 1, b"synthetic segment 1", 5000, 10000)
    entered, release = Event(), Event()

    class BlockingCaptionModel:
        def __init__(self):
            self.images = []

        def caption_variant(self, image_b64, _style):
            from base64 import b64decode
            image = b64decode(image_b64)
            self.images.append(image)
            if len(self.images) == 1:
                entered.set()
                assert release.wait(30)
            return "A person wearing a blue jacket."

    model = BlockingCaptionModel()
    scheduler = CaptionScheduler(store, model, max_jobs=3, max_bytes=64)
    app, _ = app_with_live(tmp_path, model, scheduler=scheduler)

    def candidate(track, evidence, crop):
        return {"track_id": track, "evidence_id": evidence, "offset_ms": 500,
                "window_seq": 0, "crop_jpeg_b64": b64encode(crop).decode(),
                "scene_jpeg_b64": b64encode(b"scene").decode(), "bbox": [0.1, 0.2, 0.4, 0.8],
                "detection_scope_version": 1, "overlap_detected": False}

    with TestClient(app) as client:
        route = f"/internal/live/sessions/{session_id}/observations"
        first = client.post(route, json=candidate("track-1", "e1", b"crop-1"))
        assert first.json()["accepted"] is True
        assert entered.wait(2)

        second = client.post(route, json=candidate("track-2", "e2old", b"crop-old"))
        replacement = client.post(route, json=candidate("track-2", "e2new", b"crop-new"))
        third = client.post(route, json=candidate("track-3", "e3", b"crop-3"))
        overflow = client.post(route, json=candidate("track-4", "e4", b"crop-4"))
        assert second.json()["accepted"] is True
        assert replacement.json()["replaced"] is True
        assert third.json()["accepted"] is True
        assert overflow.json()["accepted"] is False
        assert len(scheduler.jobs) == 2
        assert len(set(scheduler.jobs)) == 2
        assert len(scheduler.jobs) + scheduler.running <= scheduler.max_jobs
        assert scheduler.bytes <= scheduler.max_bytes
        assert len([key for key in scheduler.jobs if key[1] == "track-2"]) == 1

        release.set()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and (len(model.images) < 3 or scheduler.running or scheduler.jobs):
            time.sleep(0.01)
        assert model.images == [b"crop-1", b"crop-new", b"crop-3"]
        status = client.get(f"/api/live/sessions/{session_id}").json()

    assert status["stats"]["pending"] == 0
    assert status["stats"]["skipped"] >= 2


def test_stop_closes_admission_and_late_caption_cannot_publish(tmp_path, monkeypatch):
    store = LiveStore(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment", 0, 5000)
    entered, release, finished = Event(), Event(), Event()

    class SlowCaptionModel:
        def caption_variant(self, _image_b64, _style):
            entered.set()
            assert release.wait(3)
            finished.set()
            return "A person wearing a blue jacket."

    scheduler = CaptionScheduler(store, SlowCaptionModel(), max_jobs=2)
    app, _ = app_with_live(tmp_path, SlowCaptionModel(), scheduler=scheduler)
    monkeypatch.setenv("LIVE_STOP_DEADLINE_SECONDS", "0.02")
    body = {"track_id": "track-1", "evidence_id": "lateevidence", "offset_ms": 500,
            "window_seq": 0, "crop_jpeg_b64": b64encode(b"crop").decode(),
            "scene_jpeg_b64": b64encode(b"scene").decode(), "bbox": [0.1, 0.2, 0.4, 0.8],
            "detection_scope_version": 1, "overlap_detected": False}

    with TestClient(app) as client:
        route = f"/internal/live/sessions/{session_id}/observations"
        accepted = client.post(route, json=body)
        assert accepted.json()["accepted"] is True
        assert entered.wait(2)
        stopped = client.post(f"/api/live/sessions/{session_id}/stop")
        late = client.post(route, json={**body, "evidence_id": "toolate"})
        release.set()
        assert finished.wait(2)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and store.get(session_id)["status"] not in ("stopped", "stopped_partial"):
            time.sleep(.01)
        snapshot = store.snapshot(session_id)

    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped_partial"
    assert late.status_code == 409
    assert all(row["evidence_id"] != "lateevidence" for row in snapshot[2])


def test_duplicate_candidate_retry_after_lost_ack_creates_one_job_and_evidence(tmp_path):
    store = LiveStore(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment", 0, 5000)
    entered, release = Event(), Event()

    class BlockingCaptionModel:
        def __init__(self):
            self.calls = 0

        def caption_variant(self, _image_b64, _style):
            self.calls += 1
            entered.set()
            assert release.wait(3)
            return "A person wearing a blue jacket."

    model = BlockingCaptionModel()
    scheduler = CaptionScheduler(store, model)
    app, _ = app_with_live(tmp_path, model, scheduler=scheduler)
    body = {"track_id": "track1", "evidence_id": "candidate1", "offset_ms": 1000,
            "window_seq": 0, "crop_jpeg_b64": b64encode(b"crop").decode(),
            "scene_jpeg_b64": b64encode(b"scene").decode(), "bbox": [0.1, 0.2, 0.4, 0.8],
            "detection_scope_version": 1, "overlap_detected": False}

    with TestClient(app) as client:
        route = f"/internal/live/sessions/{session_id}/observations"
        original = client.post(route, json=body)
        assert original.status_code == 202
        assert entered.wait(2)
        retry = client.post(route, json=body)
        release.set()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with store.connect() as db:
                pending = db.execute("SELECT pending FROM live_windows WHERE session_id=? AND window_seq=0",
                                     (session_id,)).fetchone()["pending"]
            if pending == 0:
                break
            time.sleep(0.01)
        assert retry.status_code == 202
        assert retry.json()["duplicate"] is True
        window = store.close_window(session_id, 0)
        _, version, rows = store.snapshot(session_id)

    assert window["version"] == 1
    assert version == 1
    assert model.calls == 1
    assert [row["evidence_id"] for row in rows] == ["candidate1"]


def test_sixty_track_refreshes_stay_bounded_and_do_not_starve_other_tracks(tmp_path):
    store = LiveStore(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    store.commit_segment(session_id, 0, b"synthetic segment", 0, 5000)
    store.commit_segment(session_id, 1, b"synthetic segment 1", 5000, 10000)
    entered, release = Event(), Event()

    class FairCaptionModel:
        def __init__(self):
            self.images = []

        def caption_variant(self, image_b64, _style):
            from base64 import b64decode
            image = b64decode(image_b64)
            self.images.append(image)
            if len(self.images) == 1:
                entered.set()
                assert release.wait(30)
            return "A person wearing a blue jacket."

    model = FairCaptionModel()
    scheduler = CaptionScheduler(store, model, max_jobs=61, max_bytes=4096)
    app, _ = app_with_live(tmp_path, model, scheduler=scheduler)

    def candidate(index, version=0):
        track = f"track-{index:02d}"
        offset_ms = 6500 if index == 0 and version else 500
        window_seq = offset_ms // 5000
        return {"track_id": track, "evidence_id": f"e{index:02d}{version}", "offset_ms": offset_ms,
                "window_seq": window_seq, "crop_jpeg_b64": b64encode(f"crop-{index:02d}-{version}".encode()).decode(),
                "scene_jpeg_b64": b64encode(b"scene").decode(), "bbox": [0.1, 0.2, 0.4, 0.8],
                "detection_scope_version": 1, "overlap_detected": False}

    with TestClient(app) as client:
        route = f"/internal/live/sessions/{session_id}/observations"
        first = client.post(route, json=candidate(0))
        assert first.status_code == 202, first.text
        assert first.json()["accepted"] is True
        assert entered.wait(2)

        for index in range(1, 60):
            response = client.post(route, json=candidate(index))
            assert response.status_code == 202 and response.json()["accepted"] is True
        # While track 0's first caption is running, refreshes replace its one
        # waiting candidate. Other tracks retain their admission slots.
        stale_refresh = client.post(route, json=candidate(0, 1))
        newest = client.post(route, json=candidate(0, 2))

        assert stale_refresh.status_code == newest.status_code == 202
        assert newest.json()["replaced"] is True
        assert len(scheduler.jobs) == 60
        assert len(scheduler.order) == 60
        assert len(set(scheduler.order)) == 60
        assert len(scheduler.jobs) + scheduler.running <= scheduler.max_jobs
        assert scheduler.bytes <= scheduler.max_bytes
        assert len([key for key in scheduler.jobs if key[1] == "track-00"]) == 1

        release.set()
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and len(model.images) < 61:
            time.sleep(0.01)

    assert len(model.images) == 61
    assert model.images[0] == b"crop-00-0"
    assert model.images[1:60] == [f"crop-{index:02d}-0".encode() for index in range(1, 60)]
    assert model.images[-1] == b"crop-00-2"
