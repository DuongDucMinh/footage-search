from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from uuid import uuid4
import json
import time

import pytest
from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.models import Ollama, grounded
from fixture_data import FULL, FixtureEngine, seed


def test_one_turn_search_intersects_spoken_scope_and_manual_filters(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        seed(client.app.state.store)
        with client.app.state.store.connect() as db:
            db.execute("UPDATE clips SET area='annex' WHERE clip_id='second'")
        all_areas = client.post("/api/search", json={"query": FULL, "method": "exhaustive"}).json()
        assert {card["area"] for card in all_areas["results"]} == {"school", "annex"}
        payload = {"method": "exhaustive", "query": FULL + " tại camera G336 hôm qua, từ 14:25 đến 14:26", "interpret": True,
                   "local_time": "2018-05-17T09:00:00-04:00"}
        response = client.post("/api/search", json=payload)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["scope"]["camera"] == "G336"
        assert [card["evidence_id"] for card in data["results"]] == ["b", "c"]
        assert data["scope"]["start"] == "2018-05-16T14:25:00-04:00"
        assert data["scope"]["end"] == "2018-05-16T14:26:00-04:00"
        assert client.post("/api/search", json={**payload, "area": "school"}).status_code == 422
        assert client.post("/api/search", json={**payload, "camera": "G639"}).status_code == 422
        assert client.post("/api/search", json={
            **payload, "start": "2018-05-16T14:27:00-04:00",
        }).status_code == 422


def test_spoken_camera_name_limits_search_and_unknown_location_fails_mvp_09(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        store = client.app.state.store
        seed(store)
        with store.connect() as db:
            db.execute("UPDATE clips SET area='Mall' WHERE clip_id='second'")
            db.execute("INSERT INTO camera_names VALUES ('Mall', 'G336', 'Siêu thị')")
        payload = {"method": "exhaustive", "interpret": True, "query": FULL + " ở siêu thị"}
        response = client.post("/api/search", json=payload)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["scope"]["area"] == "Mall" and data["scope"]["camera"] == "G336"
        assert data["coverage"]["selected"] == 1
        assert [card["evidence_id"] for card in data["results"]] == ["b", "c"]
        assert client.post("/api/search", json={**payload, "area": "school"}).status_code == 422
        response = client.post("/api/search", json={**payload, "query": FULL + " ở bến xe"})
        assert response.status_code == 422
        assert "địa điểm" in response.json()["detail"]


@pytest.mark.parametrize(("scope_text", "expected"), [
    ("ở đường phố và siêu thị", {"first", "second"}),
    ("ở các camera G639, G336 và G777 trong khu vực school", {"first", "second", "no-clock"}),
    ('trong clip "first.mp4" hoặc "second.mp4"', {"first", "second"}),
    ('ở siêu thị và clip "first.mp4"', {"first", "second"}),
    ('ở camera G639 trong clip "first.mp4"', {"first"}),
    ("ở đường phố và bến xe", None),
    ("ở camera G639 và camera G999", None),
    ('ở siêu thị trong clip "first.mp4"', None),
])
def test_spoken_source_lists_mvp_09(tmp_path, scope_text, expected):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        store = client.app.state.store
        seed(store)
        with store.connect() as db:
            db.executemany("INSERT INTO camera_names VALUES ('school', ?, ?)",
                           [("G639", "Đường phố"), ("G336", "Siêu thị")])
        payload = {"method": "exhaustive", "interpret": True, "query": FULL + " " + scope_text}
        response = client.post("/api/search", json=payload)
        if expected is None:
            assert response.status_code == 422
            return
        assert response.status_code == 200, response.text
        data = response.json()
        assert set(data["criteria"]) == set(FULL.split(", "))
        assert {source["clip_id"] for source in data["scope"]["sources"]} == expected
        assert {card["clip_id"] for card in data["results"]} <= expected
        if expected == {"first", "second"}:
            narrowed = client.post("/api/search", json={**payload, "clip_id": "second"}).json()
            assert {source["clip_id"] for source in narrowed["scope"]["sources"]} == {"second"}


def test_one_turn_search_does_not_widen_an_unresolved_time(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        seed(client.app.state.store)
        response = client.post("/api/search", json={
            "query": "Tìm người áo đỏ từ 9h đến 10h", "interpret": True,
        })
        assert response.status_code == 422
        assert "ngày" in response.json()["detail"].casefold()


def test_search_ranking_and_evidence_mvp_02_04_05_06(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        run_ids = seed(client.app.state.store, create_media=True)
        response = client.post("/api/search", json={"area": "school", "query": FULL, "method": "exhaustive"})
        assert response.status_code == 200, response.text
        payload = response.json()
        results = payload["results"]
        assert [(item["evidence_id"], item["matched_count"]) for item in results] == [
            ("a", 3), ("b", 2), ("c", 2), ("d2", 1),
        ]
        assert payload["coverage"] == {
            "selected": 4, "searched": 3, "cameras": 3, "pending": 1, "failed": 0,
            "missing_time": 0, "outside_time": 0, "partial": 1,
        }
        assert results[1]["conditions"][2]["status"] == "unknown"
        assert results[2]["conditions"][0]["status"] == "mismatch"
        assert results[0]["track_id"] == results[1]["track_id"] == "shared"
        assert results[0]["run_id"] != results[1]["run_id"]
        assert results[3]["offset_ms"] == 3200
        assert results[3]["condition_count"] == 3
        assert client.get("/").status_code == 200
        for item in results[:2]:
            media = client.get(item["media_url"], headers={"Range": "bytes=0-63"})
            assert media.status_code == 206
            assert media.headers["content-range"].startswith("bytes 0-63/")
            assert media.content[4:8] == b"ftyp"
            assert client.get(item["thumbnail_url"]).status_code == 200
        assert client.get(f"/media/evidence/{run_ids['first']}/b").status_code == 404

        filtered = client.post("/api/search", json={
            "area": "school", "camera": "G336", "clip_id": "second", "query": FULL, "method": "exhaustive",
        }).json()
        assert [item["evidence_id"] for item in filtered["results"]] == ["b", "c"]

        time_params = {
            "area": "school", "query": FULL, "method": "exhaustive",
            "start": "2018-05-16T18:25:01.200+00:00", "end": "2018-05-16T18:25:01.600+00:00",
        }
        by_time = client.post("/api/search", json=time_params).json()
        assert [item["evidence_id"] for item in by_time["results"]] == ["b"]
        assert by_time["coverage"]["pending"] == 1
        assert by_time["coverage"]["missing_time"] == 1
        assert by_time["results"][0]["recorded_at"] == "2018-05-16T14:25:01.300000-04:00"
        assert client.post("/api/search", json={**time_params, "start": "2018-05-16T18:25:01"}).status_code == 422


def test_unknown_coverage_and_service_grounding_mvp_03_04(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        seed(client.app.state.store)
        query = {"area": "school", "camera": "G336", "query": "cầm chai xanh"}
        result = client.post("/api/search", json=query).json()
        assert result["results"] == [] and result["unknown"]
        decision = grounded("cầm chai xanh", {"status": "mismatch", "evidence": "empty hands"},
                            "White baseball cap. Hands not visible.")
        assert decision == {"label": "cầm chai xanh", "status": "unknown", "reason": None}
        assert grounded("mũ trắng", {"status": "match", "evidence": "white cap"},
                        "She wears a white cap.")["status"] == "match"
        assert grounded("áo lam", {"status": "match", "evidence": "white lab coat"},
                        "Wearing a white lab coat.", "blue upper-body clothing")["status"] == "unknown"
        assert grounded("áo sọc trắng", {"status": "match", "evidence": "white shirt"},
                        "Wearing a white shirt.", "white striped shirt")["status"] == "unknown"


def test_model_verdict_uses_each_frames_own_evidence(monkeypatch):
    model = Ollama()
    decisions = {
        "frame_0": {"criterion_0": {"status": "match", "evidence": "dark pants"}},
        "frame_1": {"criterion_0": {"status": "match", "evidence": "dark pants"}},
    }

    def reply(system, prompt, schema):
        assert schema["required"] == ["frame_0", "frame_1"]
        assert schema["properties"]["frame_1"]["required"] == ["criterion_0"]
        assert "dark pants" in prompt
        return decisions

    monkeypatch.setattr(model, "chat", reply)
    responses = model.evaluate([("quần tối màu", "dark pants")], [
        {"evidence_id": "visible", "caption": "Wearing dark pants."},
        {"evidence_id": "hidden", "caption": "The lower body is occluded."},
    ])
    assert responses["visible"][0]["status"] == "match"
    assert responses["hidden"][0]["status"] == "unknown"


def test_caption_uses_bounded_text_instead_of_structured_match_output(monkeypatch):
    def reply(request, timeout):
        body = json.loads(request.data)
        assert "format" not in body
        assert body["options"]["num_predict"] == 160
        assert body["messages"][-1]["images"] == ["encoded-frame"]
        return BytesIO(json.dumps({
            "done_reason": "length",
            "message": {"content": "A person wears a gray shirt. They are carrying a"},
        }).encode())

    monkeypatch.setattr("footage_search.models.urlopen", reply)
    assert Ollama().caption("encoded-frame") == "A person wears a gray shirt."


def test_search_reports_live_progress_and_cleans_up_mvp_11(tmp_path):
    parsing, resume = Event(), Event()

    class WaitingEngine(FixtureEngine):
        def parse(self, query):
            parsing.set()
            assert resume.wait(5)
            return super().parse(query)

    token = str(uuid4())
    route = f"/api/search/progress/{token}"
    with TestClient(create_app(tmp_path, WaitingEngine(), worker=False)) as client:
        seed(client.app.state.store)
        payload = {"query": FULL, "method": "exhaustive", "progress_id": token}
        with ThreadPoolExecutor(max_workers=1) as pool:
            search = pool.submit(client.post, "/api/search", json=payload)
            try:
                assert parsing.wait(5)
                assert client.get(route).json() == {"percent": 20, "stage": "parse"}
                assert client.get(f"/api/search/progress/{uuid4()}").json() is None
                assert client.post("/api/search", json=payload).status_code == 409
            finally:
                resume.set()
            assert search.result(timeout=5).json()["results"]
        assert client.get(route).json() is None
        assert client.post("/api/search", json={**payload, "start": "invalid"}).status_code == 422
        assert client.get(route).json() is None


def test_clip_progress_follows_latest_run_mvp_01(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        response = client.post("/api/clips", data={"area": "school", "camera": "G639"},
                               files={"file": ("clip.mp4", b"fixture", "video/mp4")})
        assert response.status_code == 202
        clip_id = response.json()["clip_id"]
        store = client.app.state.store

        clip, = client.get("/api/clips").json()
        assert (clip["status"], clip["analysis_percent"]) == ("queued", None)
        run = store.claim()["run_id"]
        store.update_progress(run, "analyze", 62)
        clip, = client.get("/api/clips").json()
        assert (clip["status"], clip["stage"], clip["analysis_percent"]) == ("running", "analyze", 62)

        store.fail(run, "fixture error")
        assert client.post(f"/api/clips/{clip_id}/retry").status_code == 202
        clip, = client.get("/api/clips").json()
        assert (clip["status"], clip["stage"], clip["analysis_percent"]) == ("queued", None, None)


def test_upload_invalid_video_and_retry_mvp_01(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine())) as client:
        response = client.post("/api/clips", data={"area": "school", "camera": "G639"},
                               files={"file": ("bad.mp4", b"not video", "video/mp4")})
        assert response.status_code == 202
        clip_id = response.json()["clip_id"]
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            rows = client.get("/api/clips").json()
            if rows and rows[0]["status"] == "error":
                break
            time.sleep(0.05)
        assert rows[0]["status"] == "error"
        assert rows[0]["published_run"] is None
        assert "Không đọc được video" in rows[0]["error"]
        assert client.post(f"/api/clips/{clip_id}/retry").status_code == 202


def test_track_frames_clip_previews_and_legacy_mvp_08(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        run_ids = seed(client.app.state.store, create_media=True)
        first, second = run_ids["first"], run_ids["second"]
        # Keep this run as a legacy example with no tracking metadata.
        (tmp_path / "runs" / second / "tracks.json").unlink()
        legacy = client.get(f"/api/evidence/{second}/b").json()
        assert legacy["samples"] == []
        assert [(frame["evidence_id"], frame["box"]) for frame in legacy["frames"]] == [("b", None)]

        samples = [[2100, .1, .2, .4, .8], [3200, .2, .2, .5, .8]]
        directory = tmp_path / "runs" / first
        (directory / "tracks.json").write_text(json.dumps({
            "split": [samples[0], [2100, *samples[0][1:]], samples[1],
                      [4000, 0, 0, 0, 0], [5000, 0, 0, 1]],
            "shared": [[1100, .3, .1, .5, .9]],
            "adjacent": [[3367, *samples[1][1:]]],
        }))
        gallery = client.get(f"/api/evidence/{first}/d2").json()
        assert gallery["track_id"] == "split"
        assert gallery["samples"] == samples
        assert gallery["intervals"] == [
            {"start_ms": 2100, "end_ms": 2100},
            {"start_ms": 3200, "end_ms": 3200},
        ]
        assert gallery["linked"] is False
        assert [frame["evidence_id"] for frame in gallery["frames"]] == ["d1", "d2"]
        assert [(frame["offset_ms"], frame["box"]) for frame in gallery["frames"]] == [
            (2100, samples[0][1:]), (3200, samples[1][1:]),
        ]
        assert client.get(f"/api/evidence/{second}/d2").status_code == 404
        assert client.get(gallery["frames"][1]["url"]).content.startswith(b"\xff\xd8")

        clips = {item["clip_id"]: item for item in client.get("/api/clips").json()}
        assert clips["first"]["has_tracking"]
        assert not clips["second"]["has_tracking"]
        thumbnails = [client.get(clips[clip_id]["preview_url"]).content for clip_id in ("first", "second")]
        assert all(image.startswith(b"\xff\xd8") for image in thumbnails)
        assert thumbnails[0] != thumbnails[1]
        # The browser fixture also shows unprocessed clips in the library.
        assert client.get(clips["elsewhere"]["preview_url"]).headers["content-type"] == "image/jpeg"
