from io import BytesIO
import json
import time

from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.models import Ollama, grounded
from fixture_data import FULL, FixtureEngine, seed


def test_search_ranking_and_evidence_mvp_02_04_05_06(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        run_ids = seed(client.app.state.store, create_media=True)
        response = client.post("/api/search", json={"area": "school", "query": FULL})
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
            "area": "school", "camera": "G336", "clip_id": "second", "query": FULL,
        }).json()
        assert [item["evidence_id"] for item in filtered["results"]] == ["b", "c"]

        time_params = {
            "area": "school", "query": FULL,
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
        legacy = client.get(f"/api/evidence/{second}/b").json()
        assert legacy["samples"] == []
        assert [(frame["evidence_id"], frame["box"]) for frame in legacy["frames"]] == [("b", None)]

        samples = [[2100, .1, .2, .4, .8], [3200, .2, .2, .5, .8]]
        directory = tmp_path / "runs" / first
        (directory / "tracks.json").write_text(json.dumps({"split": samples, "shared": [[1100, .3, .1, .5, .9]]}))
        gallery = client.get(f"/api/evidence/{first}/d2").json()
        assert gallery["samples"] == samples
        assert [frame["evidence_id"] for frame in gallery["frames"]] == ["d1", "d2"]
        assert gallery["frames"][1]["offset_ms"] == 3200
        assert gallery["frames"][1]["box"] == samples[1][1:]
        assert client.get(f"/api/evidence/{second}/d2").status_code == 404
        assert client.get(gallery["frames"][1]["url"]).content.startswith(b"\xff\xd8")

        clips = {item["clip_id"]: item for item in client.get("/api/clips").json()}
        assert clips["first"]["has_tracking"]
        assert not clips["second"]["has_tracking"]
        thumbnails = [client.get(clips[clip_id]["preview_url"]).content for clip_id in ("first", "second")]
        assert all(image.startswith(b"\xff\xd8") for image in thumbnails)
        assert thumbnails[0] != thumbnails[1]
