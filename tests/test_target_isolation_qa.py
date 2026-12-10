"""Independent regressions for target isolation at caption admission."""
from threading import Event
import time
import json
import sys
from types import SimpleNamespace

import pytest
from base64 import b64encode
from fastapi import FastAPI
from fastapi.testclient import TestClient

from footage_search.live.local import LiveRemote
from footage_search.live.pipeline import FramePipeline
from footage_search.live.routes import register_cloud_routes
from footage_search.live.scheduler import CaptionScheduler
from footage_search.live.store import LiveStore
from footage_search.visuals import boxes_overlap, has_other_person_overlap
from footage_search.storage import Store
from footage_search.worker import process
from fixture_data import encode_fixture


@pytest.mark.parametrize(
    ("target", "other", "expected"),
    [
        ((10, 10, 50, 80), (50, 10, 80, 80), False),  # touching edges only
        ((10, 10, 50, 80), (49, 10, 80, 80), True),   # one-pixel intersection
        ((10, 10, 90, 90), (30, 30, 40, 40), True),    # nested detection
        ((10, 10, 50, 80), (60, 10, 90, 80), False),
    ],
)
def test_bbox_overlap_is_fail_closed_for_any_shared_pixels(target, other, expected):
    assert boxes_overlap(target, other) is expected
    assert has_other_person_overlap(target, [other]) is expected
    assert has_other_person_overlap(target, []) is False


class _Ids:
    def int(self):
        return self

    def cpu(self):
        return self

    def tolist(self):
        return [7, 8]


class _Coordinates(_Ids):
    def tolist(self):
        return [[10, 10, 110, 110], [80, 10, 150, 110]]


class _TwoPeople:
    class _Boxes:
        id = _Ids()
        xyxy = _Coordinates()

    def track(self, _frame, **_kwargs):
        return [type("Result", (), {"boxes": self._Boxes()})()]


class _CaptureRemote(LiveRemote):
    def __init__(self):
        super().__init__("http://fixture.invalid")
        self.candidates = []

    def request(self, method, path, data=None, content_type="application/json", headers=None):
        if "/observations" in path:
            self.candidates.append(data)
        return {"accepted": True}


def test_live_pipeline_transmits_overlap_scope_for_all_detected_targets():
    import cv2
    import numpy as np

    frame = np.full((128, 160, 3), 120, dtype=np.uint8)
    ok, image = cv2.imencode(".jpg", frame)
    assert ok
    remote = _CaptureRemote()
    pipeline = FramePipeline(
        "fixture-session", remote, detector=_TwoPeople(), candidate_rate=10000,
        candidate_burst=2, refresh_interval_ms=0,
    )
    pipeline.submit(0, 1000, image.tobytes())
    result = pipeline.stop(timeout=3)

    assert result["detector_error"] is None
    assert len(remote.candidates) == 2
    by_id = {item["track_id"].rsplit(":", 1)[-1]: item for item in remote.candidates}
    assert by_id["7"]["overlap_detected"] is True
    assert by_id["8"]["overlap_detected"] is True
    assert by_id["7"]["detection_scope_version"] == 1
    assert by_id["8"]["detection_scope_version"] == 1


def test_live_scheduler_captions_candidate_without_scope_and_preserves_coverage(tmp_path):
    class Model:
        calls = 0

        def parse(self, _query):
            return [("quần đen", "black pants")]

        def evaluate(self, _criteria, rows):
            return {row["evidence_id"]: [{"label": "quần đen", "status": "match",
                                          "reason": "black pants"}] for row in rows}

        def caption_variant(self, _image, _style):
            self.calls += 1
            return "The person is wearing black pants."

    store = LiveStore(tmp_path)
    session = store.create("mall", "Mall1")
    session_id = session["session_id"]
    store.commit_segment(session_id, 0, b"synthetic media segment", 0, 5000)
    model = Model()
    scheduler = CaptionScheduler(store, model)
    app = FastAPI()
    register_cloud_routes(app, model, tmp_path, store=store, scheduler=scheduler)
    payload = {
        "track_id": "track-1", "evidence_id": "legacycandidate", "offset_ms": 1000,
        "window_seq": 0, "crop_jpeg_b64": b64encode(b"synthetic crop").decode(),
        "scene_jpeg_b64": b64encode(b"synthetic scene").decode(),
        "bbox": [0.1, 0.1, 0.8, 0.9],
        # No detection_scope_version or overlap_detected: old clients cannot
        # prove that the crop contains only its tracked subject.
    }

    with TestClient(app) as client:
        response = client.post(f"/internal/live/sessions/{session_id}/observations", json=payload)
        assert response.status_code == 202, response.text
        deadline = time.monotonic() + 3
        pending = 1
        while time.monotonic() < deadline:
            with store.connect() as db:
                pending = db.execute("SELECT pending FROM live_windows WHERE session_id=? AND window_seq=0",
                                     (session_id,)).fetchone()["pending"]
            if pending == 0:
                break
            time.sleep(0.01)
        assert pending == 0
        store.close_window(session_id, 0)
        _, _, rows = store.snapshot(session_id)
        search = client.post(f"/api/live/sessions/{session_id}/search", json={
            "query": "người mặc quần đen", "method": "exhaustive",
        })

    with store.connect() as db:
        window = dict(db.execute("SELECT * FROM live_windows WHERE session_id=?", (session_id,)).fetchone())
    session_state = store.get(session_id)
    assert len(rows) == 1, (session_state["status"], session_state["error"],
                            {k: window[k] for k in ("pending", "admitted", "skipped", "skip_reasons", "state")})
    assert rows[0]["caption"] == "The person is wearing black pants."
    assert rows[0]["overlap_detected"] == 1
    assert model.calls == 1
    assert search.status_code == 200
    assert len(search.json()["results"]) == 1
    assert search.json()["results"][0]["conditions"][0]["status"] == "match"
    assert search.json()["unknown"] is False


def test_recovered_legacy_live_candidate_is_captioned_and_keeps_coverage(tmp_path):
    class Model:
        calls = 0

        def caption_variant(self, _image, _style):
            self.calls += 1
            return "The person is wearing black pants."

    store = LiveStore(tmp_path)
    session_id = store.create("mall", "Mall1")["session_id"]
    store.commit_segment(session_id, 0, b"synthetic media segment", 0, 5000)
    store.open_window(session_id, 0, 0, 5000)
    body = {"track_id": "track-1", "evidence_id": "recoveredlegacy", "offset_ms": 1000,
            "window_seq": 0, "bbox": [0.1, 0.1, 0.8, 0.9]}
    store.accept_candidate(session_id, body, b"synthetic crop", b"synthetic scene")

    model = Model()
    scheduler = CaptionScheduler(store, model)
    app = FastAPI()
    register_cloud_routes(app, model, tmp_path, store=store, scheduler=scheduler)
    with TestClient(app):
        deadline = time.monotonic() + 3
        pending = 1
        while time.monotonic() < deadline:
            with store.connect() as db:
                pending = db.execute("SELECT pending FROM live_windows WHERE session_id=? AND window_seq=0",
                                     (session_id,)).fetchone()["pending"]
            if pending == 0:
                break
            time.sleep(0.01)
        assert pending == 0
        store.close_window(session_id, 0)
        _, _, rows = store.snapshot(session_id)

    assert len(rows) == 1
    assert rows[0]["caption"] == "The person is wearing black pants."
    assert rows[0]["overlap_detected"] == 1
    assert model.calls == 1


def test_upload_worker_captions_overlapping_boxes_and_keeps_both_observations(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    weights = tmp_path / "fixture.pt"
    weights.touch()
    monkeypatch.setenv("FOOTAGE_DETECTOR", str(weights))
    monkeypatch.setenv("FOOTAGE_DEVICE", "cpu")
    monkeypatch.setenv("FOOTAGE_CAPTION_STYLE", "free_target")
    monkeypatch.setenv("FOOTAGE_CAPTION_INTERVAL", "60")
    monkeypatch.setenv("FOOTAGE_SEARCH_METHOD", "bm25")

    class Tensor(list):
        def int(self):
            return self

        def cpu(self):
            return self

        def tolist(self):
            return list(self)

    class Detector:
        def __init__(self, _weights):
            pass

        def track(self, _frame, **_kwargs):
            return [type("Result", (), {"boxes": SimpleNamespace(
                id=Tensor([9, 10]), xyxy=Tensor([[20, 20, 140, 120], [100, 30, 180, 130]]),
            )})()]

    class Model:
        model = "fixture-vlm"

        def __init__(self):
            self.calls = 0

        def caption_variant(self, _image, _style):
            self.calls += 1
            return "The person is wearing black pants."

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=Detector))
    store = Store(tmp_path)
    encode_fixture(tmp_path / "overlap.mp4", "green")
    store.add("overlap-test", "Mall", "Mall1", "overlap.mp4", None, "overlap.mp4")
    job = store.claim()
    model = Model()

    process(store, model, job, Event())

    observations = store.observations(job["run_id"])
    trace = json.loads((tmp_path / "traces.jsonl").read_text(encoding="utf-8"))
    assert observations
    assert all(row["caption_raw"] == "The person is wearing black pants."
               for row in observations)
    assert all(row["facts"] for row in observations)
    assert model.calls == len(observations)
    assert trace["counts"].get("overlap_caption_skips", 0) == 0


def test_legacy_upload_without_detection_metadata_preserves_match_and_coverage(tmp_path):
    from fastapi.testclient import TestClient
    from footage_search.app import create_app
    from hybrid_fixture import FixtureEngine

    class BlackPantsEngine(FixtureEngine):
        def parse(self, _query):
            return [("quần đen", "black pants")]

        def evaluate(self, criteria, rows):
            return {row["evidence_id"]: [{"label": criteria[0][0], "status": "match",
                                            "reason": "black pants"}] for row in rows}

    with TestClient(create_app(tmp_path, BlackPantsEngine(), worker=False)) as client:
        store = client.app.state.store
        store.add("legacy", "Mall", "Mall1", "legacy.mp4", None, "synthetic")
        job = store.claim()
        row = {"evidence_id": "legacy", "track_id": "1", "offset_ms": 1000,
               "caption": "wearing | black pants", "facts": [{"relation": "wearing",
               "description": "black pants", "excerpt": "wearing | black pants"}]}
        store.publish(job["run_id"], "legacy", 5000, "full", "{}", "{}", [row])
        response = client.post("/api/search", json={"area": "Mall", "camera": "Mall1",
                                   "query": "người mặc quần đen", "method": "exhaustive"})

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["results"]) == 1
    assert payload["results"][0]["conditions"][0]["status"] == "match"
    assert payload["unknown"] is True  # Upload was searched fully; live federation is unavailable.
    assert payload["coverage"]["searched"] == 1
    assert payload["source_coverage"]["upload"]["state"] == "complete"
