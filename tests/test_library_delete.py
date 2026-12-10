"""Deletion through the library API preserves unrelated synthetic clips."""
from fastapi.testclient import TestClient

from footage_search.app import create_app
from fixture_data import FixtureEngine, FULL


def test_delete_uploaded_clip_removes_media_and_index_only_for_selected_clip(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        store = client.app.state.store
        sources = tmp_path / "sources"
        sources.mkdir(exist_ok=True)
        for clip in ("first", "second"):
            (sources / f"{clip}.mp4").write_bytes(b"synthetic")
            store.add(clip, "area", "camera", clip, None, f"sources/{clip}.mp4")
            job = store.claim()
            run_dir = tmp_path / "runs" / job["run_id"]
            run_dir.mkdir(parents=True)
            (run_dir / "video.mp4").write_bytes(b"synthetic")
            store.publish(job["run_id"], clip, 1000, "full", "{}", "{}", [{
                "evidence_id": f"{clip}-evidence", "track_id": "1", "offset_ms": 0,
                "caption": '{"áo sọc": "match"}', "facts": {},
            }])
        before = {row["clip_id"]: row["published_run"] for row in store.clips()}
        result = client.post("/api/search", json={"query": FULL, "method": "bm25"})
        assert result.status_code == 200
        response = client.delete("/api/clips/first")
        assert response.status_code == 204
        assert [row["clip_id"] for row in store.clips()] == ["second"]
        assert not (sources / "first.mp4").exists()
        assert not (tmp_path / "runs" / before["first"]).exists()
        assert (sources / "second.mp4").exists()
        assert (tmp_path / "runs" / before["second"] / "video.mp4").exists()
        with store.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM observations WHERE evidence_id='first-evidence'").fetchone()[0] == 0
            assert db.execute("SELECT COUNT(*) FROM caption_details WHERE evidence_id='first-evidence'").fetchone()[0] == 0
            for table in ("pilot_bm25_whole_v4", "pilot_bm25_chunk_v4"):
                if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone():
                    assert db.execute(f"SELECT COUNT(*) FROM {table} WHERE evidence_id='first-evidence'").fetchone()[0] == 0
        assert client.delete("/api/clips/first").status_code == 404


def test_delete_rejects_running_but_removes_queued(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        store = client.app.state.store
        store.add("running", "area", "camera", "running", None, "sources/running.mp4")
        store.claim()
        store.add("queued", "area", "camera", "queued", None, "sources/queued.mp4")
        assert client.delete("/api/clips/running").status_code == 409
        assert client.delete("/api/clips/queued").status_code == 204
        assert [item["clip_id"] for item in store.clips()] == ["running"]
