"""Local live route and spool tests with a synthetic cloud transport."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.live.local import LiveRemote, LocalCapture, RemoteError, RemotePayload
from footage_search.live.media import PersistentSegmenter
from fixture_data import FixtureEngine


class FakeCloud(LiveRemote):
    def __init__(self):
        super().__init__("http://fixture.invalid")
        self.calls = []
        self.timeline = []
        self.fail_upload = False

    def request(self, method, path, data=None, content_type="application/json", headers=None, timeout=None):
        self.calls.append((method, path, data, content_type, headers or {}))
        parsed = urlsplit(path)
        if method == "GET" and parsed.path == "/api/live/config":
            return {"enabled": True, "role": "cloud", "chunk_duration_ms": 2000}
        if method == "POST" and parsed.path == "/api/live/sessions":
            return {"session_id": "synthetic-session", "status": "recording"}
        if method == "PUT" and "/segments/" in parsed.path:
            if self.fail_upload:
                raise RuntimeError("synthetic cloud outage")
            seq = int(parsed.path.rsplit("/", 1)[1])
            query = parse_qs(parsed.query)
            row = {"seq": seq, "start_ms": int(query["start_ms"][0]),
                   "end_ms": int(query["end_ms"][0]), "size": len(data)}
            if not any(item["seq"] == seq for item in self.timeline):
                self.timeline.append(row)
            return {"seq": seq, "duplicate": False}
        if method == "GET" and parsed.path.endswith("/timeline"):
            return list(self.timeline)
        if method == "GET" and parsed.path.endswith("/synthetic-session"):
            return {"session_id": "synthetic-session", "status": "recording"}
        if method == "POST" and parsed.path.endswith("/stop"):
            return {"session_id": "synthetic-session", "status": "stopped"}
        raise AssertionError(f"unexpected synthetic cloud request: {method} {path}")


class FakeSegmenter:
    def __init__(self, root, *, segment_seconds=2.0):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.closed = []
        self.finished = False

    def append(self, seq, data, *, digest=None):
        self.data = data
        return {"seq": seq, "duplicate": False, "segments": self.segments()}

    def segments(self):
        return list(self.closed)

    def manifest(self):
        return self.segments()

    def finish(self):
        if not self.closed:
            path = self.root / "segment-000000.mp4"
            path.write_bytes(b"synthetic closed segment")
            self.closed.append({"seq": 0, "path": path, "start_ms": 0, "end_ms": 2000,
                                "size": path.stat().st_size})
        self.finished = True
        return self.segments()


def test_local_chunk_ack_distinguishes_spool_from_cloud_and_retries(tmp_path, monkeypatch):
    cloud = FakeCloud()
    monkeypatch.setattr("footage_search.live.local.PersistentSegmenter", FakeSegmenter)
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=cloud,
                     live_detector=object())

    with TestClient(app) as client:
        created = client.post("/api/live/sessions", json={"area": "school", "camera": "G001"})
        assert created.status_code == 201, created.text
        session_id = created.json()["session_id"]
        route = f"/api/live/sessions/{session_id}/chunks/0"
        first = client.put(route, content=b"synthetic webm bytes")
        assert first.status_code == 200, first.text
        assert first.json()["ack_scope"] == "local_spool"
        assert first.json()["cloud_ack"] is False
        assert first.json()["spooled"] is True

        state = client.app.state.live_capture.sessions[session_id]
        segmenter = state["segmenter"]
        path = segmenter.root / "segment-000000.mp4"
        path.write_bytes(b"synthetic closed segment")
        segmenter.closed.append({"seq": 0, "path": path, "start_ms": 0, "end_ms": 2000,
                                  "size": path.stat().st_size})

        retry = client.put(route, content=b"synthetic webm bytes")
        assert retry.status_code == 200, retry.text
        assert retry.json()["duplicate"] is True
        conflict = client.put(route, content=b"different chunk bytes")
        stopped = client.post(f"/api/live/sessions/{session_id}/stop")

    assert retry.status_code == 200
    assert retry.json()["cloud_ack_segments"] == [0]
    assert conflict.status_code == 409
    assert stopped.status_code == 200
    assert state["spool_bytes"] == 0
    assert not (state["dir"] / "raw").exists()
    segment_upload = [call for call in cloud.calls if call[0] == "PUT"]
    assert len(segment_upload) == 1
    assert segment_upload[0][4]["X-Content-SHA256"]


def test_local_chunk_retains_unacknowledged_spool_when_cloud_is_down(tmp_path, monkeypatch):
    cloud = FakeCloud()
    monkeypatch.setattr("footage_search.live.local.PersistentSegmenter", FakeSegmenter)
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=cloud,
                     live_detector=object())

    with TestClient(app) as client:
        session_id = client.post("/api/live/sessions", json={"area": "school", "camera": "G001"}).json()["session_id"]
        state = client.app.state.live_capture.sessions[session_id]
        segmenter = state["segmenter"]
        path = segmenter.root / "segment-000000.mp4"
        path.write_bytes(b"synthetic closed segment")
        segmenter.closed.append({"seq": 0, "path": path, "start_ms": 0, "end_ms": 2000,
                                  "size": path.stat().st_size})
        cloud.fail_upload = True
        response = client.put(f"/api/live/sessions/{session_id}/chunks/0", content=b"synthetic webm bytes")
        stopped = client.post(f"/api/live/sessions/{session_id}/stop")

    assert response.status_code == 200
    assert response.json()["spooled"] is True
    assert response.json()["cloud_ack_segments"] == []
    assert (state["dir"] / "raw" / "chunk-00000000.webm").read_bytes() == b"synthetic webm bytes"
    assert state["spool_bytes"] == len(b"synthetic webm bytes")
    assert stopped.status_code == 200


def test_local_spool_limit_stops_admission_and_preserves_unacked_chunks(tmp_path, monkeypatch):
    cloud = FakeCloud()
    monkeypatch.setattr("footage_search.live.local.PersistentSegmenter", FakeSegmenter)
    monkeypatch.setenv("LIVE_SPOOL_MAX_BYTES", "4")
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=cloud,
                     live_detector=object())

    with TestClient(app) as client:
        session_id = client.post("/api/live/sessions", json={"area": "school", "camera": "G001"}).json()["session_id"]
        first = client.put(f"/api/live/sessions/{session_id}/chunks/0", content=b"1234")
        overflow = client.put(f"/api/live/sessions/{session_id}/chunks/1", content=b"x")
        state = client.app.state.live_capture.sessions[session_id]
        original = state["dir"] / "raw" / "chunk-00000000.webm"

        assert first.status_code == 200
        assert overflow.status_code == 507
        assert state["status"] == "spool_full"
        assert state["spool_bytes"] == 4
        assert original.read_bytes() == b"1234"
        assert not (state["dir"] / "raw" / "chunk-00000001.webm").exists()


def test_frame_route_validates_type_and_monotonic_headers_without_camera(tmp_path):
    cloud = FakeCloud()
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=cloud,
                     live_detector=object())

    with TestClient(app) as client:
        session_id = client.post("/api/live/sessions", json={"area": "school", "camera": "G001"}).json()["session_id"]
        wrong_type = client.post(f"/api/live/sessions/{session_id}/frames", content=b"x",
                                 headers={"content-type": "application/octet-stream"})
        missing_headers = client.post(f"/api/live/sessions/{session_id}/frames", content=b"x",
                                      headers={"content-type": "image/jpeg"})
        stopped = client.post(f"/api/live/sessions/{session_id}/stop")

    assert wrong_type.status_code == 415
    assert missing_headers.status_code == 400
    assert stopped.status_code == 200


def test_explicitly_forgotten_session_is_not_resurrected_from_offline_catalog_cache(tmp_path):
    class CatalogRemote:
        unavailable = False

        def request(self, method, path, data=None, **kwargs):
            if self.unavailable:
                raise RemoteError("synthetic outage", 503)
            assert method == "GET" and path == "/api/live/sessions"
            return [{"session_id": "deleted-session", "area": "school", "camera": "G001",
                     "status": "stopped", "published_through_ms": 1000}]

    remote = CatalogRemote()
    capture = LocalCapture(tmp_path, remote, min_free_bytes=0)
    assert [row["session_id"] for row in capture.list()] == ["deleted-session"]
    capture.forget("deleted-session")
    remote.unavailable = True

    assert capture.list() == []


def test_segment_proxy_forwards_range_condition_and_partial_response_headers(tmp_path):
    class RangeCloud(FakeCloud):
        def request(self, method, path, data=None, content_type="application/json", headers=None, timeout=None):
            if method == "GET" and path.endswith("/segments/0"):
                self.calls.append((method, path, data, content_type, headers or {}))
                self.segment_request_headers = headers or {}
                return RemotePayload(b"0123456789", "video/mp4", 206, {
                    "Content-Range": "bytes 10-19/100", "Accept-Ranges": "bytes", "Content-Length": "10",
                })
            return super().request(method, path, data, content_type, headers, timeout)

    cloud = RangeCloud()
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=cloud)
    with TestClient(app) as client:
        response = client.get("/api/live/sessions/synthetic-session/segments/0",
                              headers={"Range": "bytes=10-19", "If-Range": '"fixture-etag"'})

    assert response.status_code == 206
    assert response.content == b"0123456789"
    assert response.headers["content-range"] == "bytes 10-19/100"
    assert response.headers["accept-ranges"] == "bytes"
    assert cloud.segment_request_headers == {"range": "bytes=10-19", "if-range": '"fixture-etag"'}


def test_forgotten_recovered_spool_metadata_stays_deleted_after_restart_offline(tmp_path):
    import json

    class OfflineRemote:
        def request(self, method, path, data=None, **kwargs):
            raise RemoteError("synthetic outage", 503)

    root = tmp_path / "spool"
    metadata = root / "recovered-session" / "session.json"
    metadata.parent.mkdir(parents=True)
    metadata.write_text(json.dumps({"session_id": "recovered-session", "area": "school",
                                    "camera": "G001", "status": "stopped_partial"}), encoding="utf-8")
    first_boot = LocalCapture(root, OfflineRemote(), min_free_bytes=0)
    assert [row["session_id"] for row in first_boot.list()] == ["recovered-session"]

    # Represents a successful explicit cloud DELETE followed by local forget.
    first_boot.forget("recovered-session")
    second_boot = LocalCapture(root, OfflineRemote(), min_free_bytes=0)

    assert second_boot.list() == []
    assert not metadata.parent.exists()


def test_session_search_uses_full_search_timeout_not_one_inference(tmp_path, monkeypatch):
    seen = []

    class TimedRemote(FakeCloud):
        def request(self, method, path, data=None, content_type="application/json", headers=None, timeout=None):
            seen.append((path, timeout))
            return {"results": []}

    monkeypatch.setenv("LIVE_SEARCH_TIMEOUT_SECONDS", "77")
    remote = TimedRemote()
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False, live_backend=remote)) as client:
        assert client.post("/api/live/sessions/one/search", json={"query":"áo trắng"}).status_code == 200
        assert client.get("/api/live/sessions/one/tracking").status_code == 200
    assert seen == [("/api/live/sessions/one/search", 77), ("/api/live/sessions/one/tracking", remote.timeout)]
