"""Synthetic contract tests for mixed upload/live library and search sources."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from hashlib import sha256
import pytest

from fastapi.testclient import TestClient
from fastapi import FastAPI

from footage_search.app import create_app
from footage_search.live.local import LiveRemote, RemoteError, RemotePayload
from footage_search.live.store import LiveStore
from footage_search.live.routes import register_cloud_routes
from fixture_data import FULL, FixtureEngine


def observation(evidence_id, track_id, offset_ms, caption):
    return {
        "evidence_id": evidence_id, "track_id": track_id, "offset_ms": offset_ms,
        "caption": json.dumps({label: "match" for label in FULL.split(", ")}),
    }


def seed_upload(store, *, clip_id="shared", run_id="upload-run"):
    store.add(clip_id, "school", "G001", "shared.mp4", "2026-12-09T09:00:00+07:00", "original")
    with store.connect() as db:
        db.execute("UPDATE runs SET run_id=? WHERE clip_id=?", (run_id, clip_id))
    rows = [observation("same-evidence", "same-track", 1000, FULL)]
    store.publish(run_id, clip_id, 10_000, "full", "{}", "{}", rows)
    run_dir = store.root / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "tracks.json").write_text(
        json.dumps({"same-track": [[1000, .1, .1, .3, .9]]}), encoding="utf-8")


class FederatedRemote(LiveRemote):
    """In-process cloud fixture that records orchestration order and snapshots."""

    def __init__(self, sessions, *, versions=None, unavailable=False):
        super().__init__("http://federated-fixture.invalid")
        self.sessions = [dict(item) for item in sessions]
        self.versions = versions or {item["session_id"]: {"as_of_version": 1, "as_of_ms": 5000}
                                     for item in self.sessions}
        self.frozen_versions = {}
        self.unavailable = unavailable
        self.calls = []
        self.snapshot_mutator = None

    def request(self, method, path, data=None, content_type="application/json", headers=None, timeout=None):
        self.calls.append((method, path, data))
        if self.unavailable:
            raise RemoteError("synthetic live backend outage", 503)
        if method == "GET" and path == "/api/live/config":
            return {"enabled": True, "available": True, "role": "cloud",
                    "protocol_version": 2, "capabilities": ["frozen_search_snapshots"]}
        if method == "GET" and path == "/api/live/sessions":
            return [dict(item) for item in self.sessions]
        if method == "POST" and path == "/internal/live/snapshots":
            selected = data["session_ids"]
            snapshots = {session_id: dict(self.versions[session_id]) for session_id in selected}
            self.frozen_versions = snapshots
            if self.snapshot_mutator:
                self.snapshot_mutator()
            return {"snapshots": snapshots}
        if method == "POST" and path.startswith("/api/live/sessions/") and path.endswith("/search"):
            session_id = path.split("/")[4]
            version = int(data["snapshot_version"])
            return {
                "session_id": session_id,
                "as_of_version": version,
                "as_of_ms": self.frozen_versions[session_id]["as_of_ms"],
                "criteria": [label for label, _ in data["criteria"]],
                "coverage": {"selected": 1, "searched": 1, "partial": 0},
                "unknown": False,
                "results": [{
                    "clip_id": session_id, "session_id": session_id, "run_id": session_id,
                    "track_id": "same-track", "evidence_id": "same-evidence",
                    "area": "school", "camera": "G001", "clip_label": "Live G001",
                    "matched_count": len(data["criteria"]), "condition_count": len(data["criteria"]),
                    "conditions": [{"label": label, "status": "match", "reason": None}
                                   for label, _ in data["criteria"]],
                    "offset_ms": 1000, "recorded_at": "2026-12-09T09:00:00+07:00",
                    "media_url": f"/api/live/sessions/{session_id}/timeline",
                    "thumbnail_url": f"/api/live/sessions/{session_id}/images/same-evidence/crop",
                }],
            }
        raise AssertionError(f"Unexpected fixture backend request: {method} {path}")


class CountingEngine(FixtureEngine):
    def __init__(self):
        self.parse_calls = 0
        self.on_parse = None

    def parse(self, query):
        self.parse_calls += 1
        if self.on_parse:
            self.on_parse()
        return super().parse(query)


class ShirtlessEngine:
    """Deterministic parser used to exercise federated retrieval without a model."""

    def __init__(self):
        self.parse_calls = 0

    def parse(self, query):
        self.parse_calls += 1
        assert query == "người không mặc áo"
        return [("không mặc áo", "shirtless")]

    def evaluate(self, _criteria, _rows):
        raise AssertionError("explicit upper-body evidence should be resolved by grounded rules")


def make_sessions(ids=("shared", "live-two")):
    return [{"session_id": session_id, "area": "school", "camera": "G001",
             "camera_name": "Fixture camera", "label": f"Live {session_id}",
             "recorded_at": "2026-12-09T09:00:00+07:00", "status": "stopped",
             "version": 1, "published_through_ms": 5000}
            for session_id in ids]


def make_app(tmp_path, remote, engine=None):
    return create_app(tmp_path, engine or FixtureEngine(), worker=False, live_backend=remote,
                      live_detector=object())


class InProcessCloudRemote(LiveRemote):
    """HTTP adapter between two real FastAPI apps, with no socket or service process."""

    def __init__(self, client):
        super().__init__("http://cloud-testclient.invalid")
        self.client = client
        self.calls = []

    def request(self, method, path, data=None, content_type="application/json", headers=None, timeout=None):
        self.calls.append((method, path, data))
        response = self.client.request(method, path, json=data if isinstance(data, (dict, list)) else None,
                                       content=data if isinstance(data, bytes) else None,
                                       headers=headers or {})
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise RemoteError(str(detail), response.status_code)
        if response.headers.get("content-type", "").startswith("application/json"):
            return response.json()
        return RemotePayload(response.content, response.headers.get("content-type", "application/octet-stream"),
                             response.status_code,
                             {name: response.headers[name] for name in ("Content-Range", "Accept-Ranges",
                              "Content-Length", "Last-Modified", "ETag") if name in response.headers})


def test_library_namespaces_colliding_upload_and_live_ids_and_keeps_ended_session(tmp_path):
    engine = CountingEngine()
    remote = FederatedRemote(make_sessions(("shared",)))
    app = make_app(tmp_path, remote, engine)
    with TestClient(app) as client:
        seed_upload(client.app.state.store, clip_id="shared")
        # A restarted cloud store still lists completed live sessions.
        cloud_root = tmp_path / "durable-cloud"
        first_boot = LiveStore(cloud_root)
        ended = first_boot.create("school", "G001", "Fixture camera")
        first_boot.stop(ended["session_id"])
        second_boot = LiveStore(cloud_root)
        remote.sessions = [dict(second_boot.get(ended["session_id"]), camera_name="Fixture camera")]
        library = client.get("/api/library")

    assert library.status_code == 200, library.text
    keys = {item["source_key"] for item in library.json()["items"]}
    assert keys == {"upload:shared", f"live:{ended['session_id']}"}
    assert {item["source_type"] for item in library.json()["items"]} == {"upload", "live"}
    assert next(item for item in library.json()["items"] if item["source_type"] == "live")["status"] == "stopped"


def test_both_sources_parse_once_freeze_all_live_snapshots_and_namespace_results(tmp_path):
    engine = CountingEngine()
    remote = FederatedRemote(make_sessions())
    remote.snapshot_mutator = lambda: remote.versions.update({
        session_id: {"as_of_version": 2, "as_of_ms": 10_000} for session_id in remote.versions
    })
    engine.on_parse = remote.snapshot_mutator
    app = make_app(tmp_path, remote, engine)

    with TestClient(app) as client:
        seed_upload(client.app.state.store)
        response = client.post("/api/search", json={"query": FULL, "method": "exhaustive"})

    assert response.status_code == 200, response.text
    data = response.json()
    assert engine.parse_calls == 1
    assert set(data["timings_ms"]) == {"scope", "parse", "upload", "live"}
    assert all(value >= 0 for value in data["timings_ms"].values())
    snapshots = [call for call in remote.calls if call[1] == "/internal/live/snapshots"]
    assert len(snapshots) == 1
    assert set(snapshots[0][2]["session_ids"]) == {"shared", "live-two"}
    live_searches = [call[2] for call in remote.calls if call[1].endswith("/search")]
    assert {item["snapshot_version"] for item in live_searches} == {1}
    assert len(data["results"]) == 3
    assert {item["source_key"] for item in data["results"]} == {
        "upload:shared", "live:shared", "live:live-two",
    }
    assert all(item["source_type"] in ("upload", "live") for item in data["results"])
    assert data["criteria"] == FULL.split(", ")
    assert data["as_of_versions"] == {"live:shared": 1, "live:live-two": 1}
    assert data["coverage"]["selected"] == 3
    assert data["coverage"]["searched"] == 3
    assert set(data["scope"]["source_keys"]) == {"upload:shared", "live:shared", "live:live-two"}
    assert {item["source_key"] for item in data["scope"]["sources"]} == {
        "upload:shared", "live:shared", "live:live-two",
    }
    assert data["source_coverage"]["live:shared"]["as_of_ms"] == 5000
    assert data["source_coverage"]["live:live-two"]["as_of_ms"] == 5000
    assert {item["as_of_ms"] for item in live_searches} == {5000}
    assert len({json.dumps(item["criteria"], sort_keys=True) for item in live_searches}) == 1
    assert [label for label, _ in live_searches[0]["criteria"]] == FULL.split(", ")


def test_source_type_and_source_key_filters_route_only_selected_data(tmp_path):
    remote = FederatedRemote(make_sessions())
    app = make_app(tmp_path, remote)
    with TestClient(app) as client:
        seed_upload(client.app.state.store)
        upload_only = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "source_types": ["upload"],
        })
        upload_calls_after_upload_only = len(remote.calls)
        one_live = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "source_types": ["live"],
            "source_keys": ["live:live-two"], "area": "school", "camera": "G001",
        })
        empty_selection = client.post("/api/search", json={
            "query": FULL, "source_types": [],
        })

    assert upload_only.status_code == 200
    assert {item["source_type"] for item in upload_only.json()["results"]} == {"upload"}
    assert upload_calls_after_upload_only == 0
    assert one_live.status_code == 200
    assert {item["source_key"] for item in one_live.json()["results"]} == {"live:live-two"}
    snapshot = next(call[2] for call in remote.calls if call[1] == "/internal/live/snapshots")
    assert snapshot["session_ids"] == ["live-two"]
    assert empty_selection.status_code == 422


def test_mixed_catalog_time_filter_uses_each_sources_recording_interval(tmp_path):
    remote = FederatedRemote(make_sessions())
    app = make_app(tmp_path, remote)
    with TestClient(app) as client:
        seed_upload(client.app.state.store, clip_id="upload-only")
        response = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "area": "school", "camera": "G001",
            "start": "2026-12-09T09:00:06+07:00", "end": "2026-12-09T09:00:10+07:00",
        })

    assert response.status_code == 200, response.text
    assert response.json()["source_coverage"]["upload"]["selected"] == 1
    assert response.json()["source_coverage"]["live"]["selected"] == 0
    assert not any(call[1] == "/internal/live/snapshots" for call in remote.calls)


def test_legacy_clip_id_without_source_keys_keeps_upload_only_semantics(tmp_path):
    remote = FederatedRemote(make_sessions())
    app = make_app(tmp_path, remote)
    with TestClient(app) as client:
        seed_upload(client.app.state.store, clip_id="shared")
        legacy = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "clip_id": "shared",
        })
        legacy_remote_calls = len(remote.calls)
        explicitly_selected_live = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "clip_id": "shared",
            "source_keys": ["live:shared"],
        })

    assert legacy.status_code == 200
    assert [item["source_key"] for item in legacy.json()["results"]] == ["upload:shared"]
    assert legacy_remote_calls == 0
    assert explicitly_selected_live.status_code == 200
    assert [item["source_key"] for item in explicitly_selected_live.json()["results"]] == ["live:shared"]


def test_local_app_integrates_with_cloud_fastapi_catalog_snapshot_and_search(tmp_path):
    from footage_search.live.store import LiveStore

    cloud_store = LiveStore(tmp_path / "cloud-store", min_free_bytes=0)
    cloud_app = create_app(tmp_path / "cloud-app", FixtureEngine(), worker=False, live_store=cloud_store)
    with TestClient(cloud_app) as cloud_client:
        session = cloud_store.create("school", "G001", "Fixture camera",
                                     "2026-12-09T09:00:00+07:00")
        session_id = session["session_id"]
        unknown_time = cloud_store.create("school", "G002", "Fixture camera")
        unknown_time_id = unknown_time["session_id"]
        media = b"synthetic closed MP4 segment"
        cloud_store.commit_segment(session_id, 0, media, 0, 5000, sha256(media).hexdigest())
        cloud_store.open_window(session_id, 0, 0, 5000)
        cloud_store.publish_observation(session_id, {
            "evidence_id": "cloud-evidence", "track_id": "cloud-track", "offset_ms": 1000,
            "caption": json.dumps({label: "match" for label in FULL.split(", ")}),
            "caption_raw": "synthetic match", "bbox": [0.1, 0.1, 0.5, 0.9],
            "window_seq": 0, "crop_jpeg": b"synthetic crop", "scene_jpeg": b"synthetic scene",
            "overlap_detected": False,
        })
        cloud_store.close_window(session_id, 0)

        remote = InProcessCloudRemote(cloud_client)
        local_app = make_app(tmp_path / "local-app", remote, CountingEngine())
        with TestClient(local_app) as local_client:
            seed_upload(local_client.app.state.store, clip_id="upload-hit")
            library = local_client.get("/api/library")
            search_response = local_client.post("/api/search", json={
                "query": FULL, "method": "exhaustive",
            })

    assert library.status_code == 200
    assert library.json()["availability"]["live"]["available"] is True
    assert f"live:{session_id}" in {item["source_key"] for item in library.json()["items"]}
    unknown_item = next(item for item in library.json()["items"]
                        if item["source_key"] == f"live:{unknown_time_id}")
    assert unknown_item["recorded_at"] is None
    assert search_response.status_code == 200, search_response.text

    data = search_response.json()
    assert {item["source_key"] for item in data["results"]} == {"upload:upload-hit", f"live:{session_id}"}
    assert data["source_coverage"][f"live:{session_id}"]["as_of_ms"] == 5000
    assert any(path == "/internal/live/snapshots" for _, path, _ in remote.calls)
    assert any(path == f"/api/live/sessions/{session_id}/search" for _, path, _ in remote.calls)

def test_recording_camera_can_be_searched_after_first_window_without_stopping(tmp_path):
    cloud_store = LiveStore(tmp_path / "cloud-store", min_free_bytes=0)
    cloud_app = create_app(tmp_path / "cloud-app", FixtureEngine(), worker=False, live_store=cloud_store)
    with TestClient(cloud_app) as cloud_client:
        session = cloud_store.create("school", "G001", "Fixture camera")
        session_id = session["session_id"]
        key = f"live:{session_id}"
        remote = InProcessCloudRemote(cloud_client)
        with TestClient(make_app(tmp_path / "local-app", remote, CountingEngine())) as local:
            body = {"query": FULL, "method": "exhaustive", "source_types": ["live"], "source_keys": [key]}
            response = local.post("/api/search", json=body)
            assert response.status_code == 200, response.text
            waiting = response.json()
            assert waiting["unknown"] and not waiting["results"]
            assert waiting["source_coverage"][key]["state"] == "waiting_for_evidence"
            media = b"synthetic closed MP4 segment"
            cloud_store.commit_segment(session_id, 0, media, 0, 5000, sha256(media).hexdigest())
            cloud_store.open_window(session_id, 0, 0, 5000)
            cloud_store.publish_observation(session_id, {
                **observation("new", "person", 1000, FULL), "window_seq": 0,
                "bbox": [.1, .1, .4, .9], "crop_jpeg": b"crop", "scene_jpeg": b"scene",
                "overlap_detected": False,
            })
            cloud_store.close_window(session_id, 0)
            response = local.post("/api/search", json=body)
            assert response.status_code == 200, response.text
            ready = response.json()
            assert ready["source_coverage"][key]["as_of_ms"] == 5000
            assert [row["evidence_id"] for row in ready["results"]] == ["new"]
            assert cloud_store.get(session_id)["status"] == "recording"


def test_backend_down_keeps_upload_results_with_incomplete_live_coverage(tmp_path):
    remote = FederatedRemote(make_sessions(), unavailable=True)
    app = make_app(tmp_path, remote)
    with TestClient(app) as client:
        seed_upload(client.app.state.store)
        both = client.post("/api/search", json={"query": FULL, "method": "exhaustive"})
        upload_only = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "source_types": ["upload"],
        })
        live_only = client.post("/api/search", json={
            "query": FULL, "method": "exhaustive", "source_types": ["live"],
        })

    assert both.status_code == 200, both.text
    assert [item["source_key"] for item in both.json()["results"]] == ["upload:shared"]
    assert both.json()["incomplete_sources"] == ["live"]
    assert both.json()["unknown"] is True
    assert both.json()["warnings"]
    assert upload_only.status_code == 200 and upload_only.json()["unknown"] is False
    assert live_only.status_code == 503
    detail = live_only.json()["detail"]
    assert detail["source"] == "live" and detail["incomplete_sources"] == ["live"]


@pytest.mark.parametrize("method", [None, "exhaustive"])
def test_federated_shirtless_search_finds_new_session_and_pins_both_snapshots(tmp_path, method):
    cloud_root = tmp_path / "cloud-store"
    cloud_store = LiveStore(cloud_root, min_free_bytes=0)
    cloud_model = ShirtlessEngine()
    cloud_app = FastAPI()
    register_cloud_routes(cloud_app, cloud_model, cloud_root, store=cloud_store)

    def publish_session(caption, facts, evidence_id):
        session = cloud_store.create("school", "G001", "Synthetic camera")
        session_id = session["session_id"]
        cloud_store.commit_segment(session_id, 0, b"synthetic mp4 bytes", 0, 5000)
        cloud_store.open_window(session_id, 0, 0, 5000)
        cloud_store.publish_observation(session_id, {
            "evidence_id": evidence_id, "track_id": f"track-{session_id}", "offset_ms": 4000,
            "caption": caption, "caption_raw": caption, "facts": facts,
            "window_seq": 0, "crop_jpeg": b"synthetic crop", "scene_jpeg": b"synthetic scene",
            "bbox": [0.1, 0.1, 0.5, 0.9], "overlap_detected": False,
        })
        cloud_store.close_window(session_id, 0)
        cloud_store.stop(session_id)
        return cloud_store.get(session_id)

    # The old session has positive evidence of a shirt. The current session has
    # a shirtless sentence plus an older partial facts payload that omitted it.
    old = publish_session(
        "The person is wearing a red shirt.",
        [{"relation": "wearing", "description": "red shirt", "excerpt": "red shirt"}],
        "oldshirt",
    )
    current = publish_session(
        "The person is shirtless. Appearance unclear.",
        [{"relation": "wearing", "description": "glasses with a clear frame",
          "excerpt": "glasses with a clear frame"}],
        "newbare",
    )

    with TestClient(cloud_app) as cloud_client:
        remote = InProcessCloudRemote(cloud_client)
        local_model = ShirtlessEngine()
        local_app = make_app(tmp_path / "local-app", remote, local_model)
        with TestClient(local_app) as local_client:
            response = local_client.post("/api/search", json={
                "query": "người không mặc áo", "source_types": ["live"],
                **({} if method is None else {"method": method}),
            })

    assert response.status_code == 200, response.text
    data = response.json()
    assert local_model.parse_calls == 1
    assert [row["source_key"] for row in data["results"]] == [f"live:{current['session_id']}"]
    result = data["results"][0]
    assert result["evidence_id"] == "newbare"
    assert result["conditions"] == [{
        "label": "không mặc áo", "status": "match",
        "reason": "The person is shirtless.",
    }]
    assert data["as_of_versions"] == {
        f"live:{old['session_id']}": old["version"],
        f"live:{current['session_id']}": current["version"],
    }
    assert data["source_coverage"][f"live:{current['session_id']}"]["as_of_ms"] == 5000
    assert data["source_coverage"][f"live:{old['session_id']}"]["as_of_ms"] == 5000


def test_repeat_appearance_reuses_parse_but_refreezes_live_data(tmp_path, monkeypatch):
    from footage_search.models import Ollama

    engine = Ollama()
    calls = []
    monkeypatch.setattr(engine, "parse", lambda text: calls.append(text) or [("áo đỏ", "red shirt")])
    remote = FederatedRemote(make_sessions())
    with TestClient(make_app(tmp_path, remote, engine)) as client:
        def search_version():
            response = client.post("/api/search", json={"query":"áo đỏ", "source_types":["live"]})
            assert response.status_code == 200, response.text
            return response.json()["as_of_versions"]["live:shared"]
        assert search_version() == 1
        remote.versions["shared"] = {"as_of_version":2, "as_of_ms":10000}
        assert search_version() == 2
        assert calls == ["áo đỏ"]
        engine.text_model = "another-model"
        assert search_version() == 2
        assert calls == ["áo đỏ", "áo đỏ"]
