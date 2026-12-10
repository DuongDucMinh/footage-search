"""LIVE-23: an authenticated drain waits for browser media and ingest work."""
from concurrent.futures import ThreadPoolExecutor
import asyncio
from threading import Event, RLock
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx

from footage_search.app import create_app
from footage_search.live.local import LiveRemote
from fixture_data import FixtureEngine


TOKEN = "synthetic-controller-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def managed_app(tmp_path, monkeypatch, **kwargs):
    monkeypatch.setenv("LIVE_ROLE", "local")
    monkeypatch.setenv("FOOTAGE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("FOOTAGE_DEMO_ID", "synthetic-run")
    return create_app(tmp_path, FixtureEngine(), worker=False, **kwargs)


def test_controller_is_opt_in_and_rejects_foreign_tokens(tmp_path, monkeypatch):
    monkeypatch.delenv("FOOTAGE_DEMO_TOKEN", raising=False)
    with TestClient(create_app(tmp_path / "manual", FixtureEngine(), worker=False)) as client:
        assert client.post("/api/demo/prepare-stop", headers=AUTH).status_code == 404
    with TestClient(managed_app(tmp_path / "managed", monkeypatch)) as client:
        assert client.get("/api/demo/status").status_code == 401
        assert client.post("/api/demo/prepare-stop", headers={"Authorization": "Bearer other"}).status_code == 401
        state = client.get("/api/demo/status", headers=AUTH).json()
        assert state["runtime_id"] == "synthetic-run"
        assert not state["shutdown_requested"]
        assert TOKEN not in str(state)


def test_drain_waits_for_current_camera_spool_and_upload_but_not_historical_metadata(tmp_path, monkeypatch):
    app = managed_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        capture = SimpleNamespace(lock=RLock(), sessions={"camera": {"status": "recording", "spool_bytes": 12}},
                                  recovered_metadata={"old-session": {"status": "interrupted_partial"}})
        # Use a non-owning fixture capture only for the status request.
        original = getattr(app.state, "live_capture", None)
        app.state.live_capture = capture
        try:
            app.state.store.add("upload", "school", "C1", "fixture.mp4", None, "synthetic")
            state = client.post("/api/demo/prepare-stop", headers=AUTH).json()
            assert not state["ready_to_stop"]
            assert state["active_live_sessions"] == ["camera"]
            assert state["pending_uploads"] == [{"clip_id": "upload", "status": "queued"}]
            run = app.state.store.claim()
            app.state.store.fail(run["run_id"], "synthetic terminal error")
            capture.sessions["camera"]["status"] = "stopped_partial"
            state = client.get("/api/demo/status", headers=AUTH).json()
            assert not state["ready_to_stop"]
            assert state["pending_live_spool_bytes"] == {"camera": 12}
            capture.sessions["camera"]["spool_bytes"] = 0
            state = client.get("/api/demo/status", headers=AUTH).json()
            assert state["ready_to_stop"]
            assert state["shutdown_requested"]
        finally:
            if original is None:
                del app.state.live_capture
            else:
                app.state.live_capture = original


def test_drain_rejects_new_ingest_without_touching_upload_or_cloud(tmp_path, monkeypatch):
    class NoCalls(LiveRemote):
        def request(self, *args, **kwargs):
            raise AssertionError("drain must reject before accessing cloud")

    app = managed_app(tmp_path, monkeypatch, live_backend=NoCalls("http://fixture.invalid"),
                      live_detector=lambda: None)
    with TestClient(app) as client:
        assert client.post("/api/demo/prepare-stop", headers=AUTH).json()["ready_to_stop"]
        upload = client.post("/api/clips", data={"area": "school", "camera": "C1"},
                             files={"file": ("fixture.mp4", b"synthetic", "video/mp4")})
        assert upload.status_code == 409
        assert client.post("/api/clips/absent/retry").status_code == 409
        assert client.post("/api/live/sessions", json={"area": "school", "camera": "C1"}).status_code == 409
        assert app.state.store.clips() == []


def test_upload_copy_already_in_flight_is_not_mistaken_for_drained(tmp_path, monkeypatch):
    entered, release = Event(), Event()
    import footage_search.app as app_module
    original_copy = app_module.shutil.copyfileobj

    def copy_blocked(source, target, **kwargs):
        entered.set()
        assert release.wait(5), "fixture upload was not released"
        original_copy(source, target, **kwargs)

    app = managed_app(tmp_path, monkeypatch)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        monkeypatch.setattr(app_module.shutil, "copyfileobj", copy_blocked)
        task = pool.submit(client.post, "/api/clips", data={"area": "school", "camera": "C1"},
                           files={"file": ("fixture.mp4", b"synthetic", "video/mp4")})
        try:
            assert entered.wait(5)
            state = client.post("/api/demo/prepare-stop", headers=AUTH).json()
            assert state["active_operations"] == 1
            assert state["pending_uploads"] == []
            assert not state["ready_to_stop"]
        finally:
            release.set()
        assert task.result(timeout=5).status_code == 202
        state = client.get("/api/demo/status", headers=AUTH).json()
        assert state["active_operations"] == 0
        assert len(state["pending_uploads"]) == 1
        assert not state["ready_to_stop"]


def test_active_browser_sees_shutdown_flag_on_existing_status_poll(tmp_path, monkeypatch):
    class StatusCloud(LiveRemote):
        def request(self, method, path, **kwargs):
            assert method == "GET" and path.endswith("/current")
            return {"session_id": "current", "status": "recording"}

    app = managed_app(tmp_path, monkeypatch, live_backend=StatusCloud("http://fixture.invalid"))
    with TestClient(app) as client:
        capture = app.state.live_capture
        capture.sessions["current"] = {"status": "recording", "chunks": {}, "spool_bytes": 0,
            "segmenter": SimpleNamespace(manifest=lambda: []), "uploaded": set(), "error": None,
            "frames_dropped": 0}
        try:
            assert not client.get("/api/live/sessions/current").json()["shutdown_requested"]
            assert client.post("/api/demo/prepare-stop", headers=AUTH).status_code == 200
            assert client.get("/api/live/sessions/current").json()["shutdown_requested"]
        finally:
            capture.sessions.clear()


def test_streaming_multipart_upload_admitted_before_drain_finishes_before_ready(tmp_path, monkeypatch):
    app = managed_app(tmp_path, monkeypatch)

    async def exercise():
        entered, release = asyncio.Event(), asyncio.Event()

        async def body():
            yield (b'--fixture\r\nContent-Disposition: form-data; name="area"\r\n\r\nschool\r\n'
                   b'--fixture\r\nContent-Disposition: form-data; name="camera"\r\n\r\nC1\r\n'
                   b'--fixture\r\nContent-Disposition: form-data; name="file"; filename="fixture.mp4"\r\n'
                   b'Content-Type: video/mp4\r\n\r\nfirst')
            entered.set()
            await release.wait()
            yield b'last\r\n--fixture--\r\n'

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://fixture") as client:
            upload = asyncio.create_task(client.post("/api/clips", content=body(),
                headers={"Content-Type": "multipart/form-data; boundary=fixture"}))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                state = (await client.post("/api/demo/prepare-stop", headers=AUTH)).json()
                assert state["active_operations"] == 1
                assert state["pending_uploads"] == []
                assert not state["ready_to_stop"]
            finally:
                release.set()
            response = await asyncio.wait_for(upload, 3)
            assert response.status_code == 202
            async def must_not_read():
                raise AssertionError("new upload body was consumed after drain")
                yield b"unreachable"
            rejected = await client.post("/api/clips", content=must_not_read(),
                headers={"Content-Type": "multipart/form-data; boundary=fixture"})
            assert rejected.status_code == 409
            state = (await client.get("/api/demo/status", headers=AUTH)).json()
            assert not state["ready_to_stop"]
            assert len(state["pending_uploads"]) == 1
            assert state["active_operations"] == 0
            source = next((tmp_path / "sources").iterdir())
            assert source.read_bytes() == b"firstlast"
            run = app.state.store.claim()
            app.state.store.fail(run["run_id"], "synthetic terminal error")
            assert (await client.get("/api/demo/status", headers=AUTH)).json()["ready_to_stop"]

    with TestClient(app):
        asyncio.run(exercise())


def test_final_chunk_body_is_allowed_during_drain_and_keeps_controller_busy(tmp_path, monkeypatch):
    app = managed_app(tmp_path, monkeypatch, live_backend=LiveRemote("http://fixture.invalid"))

    async def exercise():
        entered, release = asyncio.Event(), asyncio.Event()
        received = []

        async def body():
            yield b"first"
            entered.set()
            await release.wait()
            yield b"last"

        def chunk(session_id, seq, data, digest):
            received.append((session_id, seq, data))
            return {"cloud_ack_segments": [0]}

        monkeypatch.setattr(app.state.live_capture, "chunk", chunk)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://fixture") as client:
            assert (await client.post("/api/demo/prepare-stop", headers=AUTH)).status_code == 200
            upload = asyncio.create_task(client.put("/api/live/sessions/current/chunks/0", content=body()))
            try:
                await asyncio.wait_for(entered.wait(), 3)
                state = (await client.get("/api/demo/status", headers=AUTH)).json()
                assert state["active_operations"] == 1
                assert not state["ready_to_stop"]
            finally:
                release.set()
            assert (await asyncio.wait_for(upload, 3)).status_code == 200
            assert received == [("current", 0, b"firstlast")]
            assert (await client.get("/api/demo/status", headers=AUTH)).json()["ready_to_stop"]

    with TestClient(app):
        asyncio.run(exercise())


def test_final_stop_request_holds_lease_until_media_finalize_returns(tmp_path, monkeypatch):
    app = managed_app(tmp_path, monkeypatch, live_backend=LiveRemote("http://fixture.invalid"))
    entered, release = Event(), Event()

    def stop(session_id):
        entered.set()
        assert release.wait(3)
        return {"session_id": session_id, "status": "stopped"}

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as pool:
        monkeypatch.setattr(app.state.live_capture, "stop", stop)
        app.state.live_capture.sessions["current"] = {"status": "stopped", "spool_bytes": 0}
        client.post("/api/demo/prepare-stop", headers=AUTH)
        task = pool.submit(client.post, "/api/live/sessions/current/stop")
        try:
            assert entered.wait(3)
            state = client.get("/api/demo/status", headers=AUTH).json()
            assert state["active_operations"] == 1
            assert not state["ready_to_stop"]
        finally:
            release.set()
        assert task.result(timeout=3).status_code == 200
        assert client.get("/api/demo/status", headers=AUTH).json()["ready_to_stop"]
