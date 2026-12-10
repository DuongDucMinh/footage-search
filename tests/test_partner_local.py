"""Partner-ready local profile tests; no external services or model weights."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.live.local import LiveRemote
from footage_search.live.scheduler import CaptionScheduler
from footage_search.live.store import LiveStore
from fixture_data import FixtureEngine
from test_live_pipeline import SyntheticDetector, synthetic_jpeg


class LocalProfileEngine(FixtureEngine):
    """Tiny deterministic query engine over fixture caption facts."""
    TERMS = {"áo sọc": "striped shirt", "mũ trắng": "white hat", "túi giấy": "paper bag"}

    def parse(self, query):
        return [(label.strip(), label.strip()) for label in query.split(",") if label.strip()]

    def evaluate(self, criteria, rows):
        verdicts = {}
        for row in rows:
            descriptions = " ".join(item["description"] for item in (row.get("facts") or []))
            verdicts[row["evidence_id"]] = [
                {"label": label, "status": "match" if self.TERMS[label] in descriptions else "unknown",
                 "reason": None}
                for label, _english in criteria
            ]
        return verdicts


class FakeCaptionModel:
    def caption_variant(self, _image_b64, _style):
        return json.dumps({"facts": [
            {"relation": "wearing", "description": "striped shirt"},
            {"relation": "wearing", "description": "white hat"},
            {"relation": "carrying", "description": "paper bag"},
        ]})


class InProcessCloudRemote(LiveRemote):
    """Adapter between separate FastAPI apps without opening a network socket."""
    def __init__(self, cloud_client):
        # Keep the partner profile's loopback cloud endpoint in configuration;
        # requests are still dispatched directly to its in-process TestClient.
        super().__init__("http://127.0.0.1:8771")
        self.cloud_client = cloud_client

    def request(self, method, path, data=None, content_type="application/json", headers=None, timeout=None):
        kwargs = {"headers": headers or {}}
        if isinstance(data, (dict, list)):
            kwargs["json"] = data
        elif isinstance(data, bytes):
            kwargs["content"] = data
        response = self.cloud_client.request(method, path, **kwargs)
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            from footage_search.live.local import RemoteError
            raise RemoteError(str(detail), response.status_code)
        if response.headers.get("content-type", "").startswith("application/json"):
            return response.json()
        return response.content


class SyntheticSegmenter:
    """One closed synthetic segment after capture flushes its final chunk."""
    def __init__(self, root, *, segment_seconds=2.0):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.closed = []

    def append(self, seq, data, *, digest=None):
        return {"seq": seq, "duplicate": False, "segments": self.segments()}

    def segments(self):
        return list(self.closed)

    def manifest(self):
        return self.segments()

    def finish(self, timeout=15.0):
        if not self.closed:
            path = self.root / "segment-000000.mp4"
            path.write_bytes(b"synthetic closed MP4 bytes")
            self.closed.append({"seq": 0, "path": path, "start_ms": 0, "end_ms": 2000,
                                "size": path.stat().st_size})
        return self.segments()

    def abort(self):
        return None


def test_local_upload_profile_works_with_live_backend_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("LIVE_BACKEND_URL", raising=False)
    monkeypatch.delenv("LIVE_ROLE", raising=False)
    app = create_app(tmp_path / "archive", FixtureEngine(), worker=False)

    with TestClient(app) as client:
        live_config = client.get("/api/live/config")
        upload = client.post("/api/clips", data={"area": "synthetic", "camera": "local-1"},
                             files={"file": ("synthetic.mp4", b"synthetic archive input", "video/mp4")})

    assert live_config.status_code == 200
    assert live_config.json()["enabled"] is False
    assert upload.status_code == 202
    assert upload.json()["status"] == "queued"
    assert (tmp_path / "archive" / "sources" / f"{upload.json()['clip_id']}.mp4").read_bytes() == b"synthetic archive input"


def test_local_camera_profile_flushes_media_to_separate_inprocess_cloud_and_searches_after_stop(
        tmp_path, monkeypatch):
    monkeypatch.delenv("LIVE_BACKEND_TOKEN", raising=False)
    monkeypatch.delenv("LIVE_ROLE", raising=False)
    monkeypatch.setattr("footage_search.live.local.PersistentSegmenter", SyntheticSegmenter)

    cloud_root = tmp_path / "cloud-role"
    local_root = tmp_path / "local-role"
    cloud_store = LiveStore(cloud_root / "live-store", min_free_bytes=0)
    caption_model = FakeCaptionModel()
    scheduler = CaptionScheduler(cloud_store, caption_model, style="json", ttl_seconds=5,
                                 media_wait_seconds=3, refresh_interval_ms=0)
    monkeypatch.setenv("LIVE_ROLE", "cloud")
    cloud_app = create_app(cloud_root / "archive", LocalProfileEngine(), worker=False,
                           live_store=cloud_store, live_scheduler=scheduler)

    with TestClient(cloud_app) as cloud_client:
        assert cloud_client.get("/api/live/config").json()["role"] == "cloud"
        monkeypatch.setenv("LIVE_ROLE", "local")
        local_app = create_app(local_root / "archive", LocalProfileEngine(), worker=False,
                               live_backend=InProcessCloudRemote(cloud_client),
                               live_detector=SyntheticDetector())
        with TestClient(local_app) as local_client:
            config = local_client.get("/api/live/config")
            assert config.status_code == 200 and config.json()["available"] is True

            created = local_client.post("/api/live/sessions", json={
                "area": "synthetic", "camera": "camera-1", "camera_name": "Fixture camera",
                "recorded_at": "2026-12-10T12:00:00+07:00",
            })
            assert created.status_code == 201, created.text
            session_id = created.json()["session_id"]
            chunk = local_client.put(f"/api/live/sessions/{session_id}/chunks/0",
                                     content=b"synthetic MediaRecorder continuation")
            assert chunk.status_code == 200, chunk.text
            assert chunk.json()["ack_scope"] == "local_spool"
            assert chunk.json()["cloud_ack"] is False
            assert (local_root / "archive" / "live" / "spool" / session_id / "raw" /
                    "chunk-00000000.webm").is_file()

            frame = local_client.post(f"/api/live/sessions/{session_id}/frames",
                content=synthetic_jpeg(), headers={"content-type": "image/jpeg",
                    "x-sequence": "0", "x-timestamp-ms": "1000"})
            assert frame.status_code == 200, frame.text

            stopped = local_client.post(f"/api/live/sessions/{session_id}/stop")
            assert stopped.status_code == 200, stopped.text
            timeline = cloud_client.get(f"/api/live/sessions/{session_id}/timeline")
            status = local_client.get(f"/api/live/sessions/{session_id}")
            library = local_client.get("/api/library")
            results = local_client.post("/api/search", json={
                "query": "áo sọc, mũ trắng, túi giấy", "method": "exhaustive",
                "source_types": ["live"],
            })

    assert stopped.json()["status"] in ("stopped", "stopped_partial")
    assert stopped.json()["media_uploaded_until_ms"] == 2000
    assert stopped.json()["published_through_ms"] == 2000
    assert timeline.status_code == 200 and len(timeline.json()) == 1
    assert status.json()["status"] in ("stopped", "stopped_partial")
    assert status.json()["local"]["spool_bytes"] == 0
    assert not (local_root / "archive" / "live" / "spool" / session_id / "raw").exists()
    assert f"live:{session_id}" in {item["source_key"] for item in library.json()["items"]}
    assert results.status_code == 200, results.text
    assert [item["source_key"] for item in results.json()["results"]] == [f"live:{session_id}"]
    assert results.json()["results"][0]["evidence_id"]
    assert results.json()["results"][0]["segment"]["url"].endswith("/segments/0")
