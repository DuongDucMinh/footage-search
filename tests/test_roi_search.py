"""ROI-01 through ROI-04 on synthetic evidence, using the public search API."""

import json

import pytest
from fastapi.testclient import TestClient

from fixture_data import FULL, FixtureEngine, seed
from footage_search.app import create_app
import hybrid_fixture


def region(run_id, **bounds):
    return {"run_id": run_id, "left": 0, "top": 0, "right": 1, "bottom": 1, **bounds}


@pytest.fixture
def archive(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        runs = seed(client.app.state.store)
        yield client, runs, {
            "query": FULL, "method": "exhaustive",
            "source_types": ["upload"], "source_keys": ["upload:first"],
            "roi": region(runs["first"]),
        }


def search(client, payload):
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_roi_01_boundaries_time_and_spoken_scope(archive):
    client, runs, payload = archive
    roi = region(runs["first"], left=0.28, bottom=0.9)
    out = search(client, {
        **payload, "roi": roi, "query": FULL + " tại camera G639", "interpret": True,
        "end": "2018-05-16T14:25:03-04:00",
    })
    assert out["scope"]["roi"] == roi
    assert out["scope"]["camera"] == "G639"
    assert out["scope"]["clip_id"] == "first"
    assert out["scope"]["source_keys"] == ["upload:first"]
    assert out["coverage"]["roi"] == {"total": 2, "inside": 1, "outside": 1, "unknown": 0}
    card, = out["results"]
    assert card["evidence_id"] == "d1"
    assert card["roi_point"] == pytest.approx([0.28, 0.9])
    assert card["source_key"] == "upload:first"
    assert card["run_id"] == runs["first"]


def test_roi_01_box_overlap_is_not_enough_and_clear_restores_search(archive):
    client, runs, payload = archive
    # The first person's box extends to x=0.16, but its foot point is at 0.10.
    roi = region(runs["first"], left=0.12, right=0.17)
    out = search(client, {**payload, "roi": roi})
    assert out["coverage"]["roi"] == {"total": 3, "inside": 0, "outside": 3, "unknown": 0}
    assert out["scope"]["roi"] == roi and out["results"] == [] and not out["unknown"]
    assert out["criteria"] == FULL.split(", ")
    old = search(client, {**payload, "roi": None})
    assert "roi" not in old["scope"] and "roi" not in old["coverage"]
    assert [r["evidence_id"] for r in old["results"]] == ["a", "d2"]
    assert all("roi_point" not in r for r in old["results"])


def test_roi_02_no_crossing_time_or_track_boundaries(archive):
    client, runs, payload = archive
    out = search(client, {**payload, "roi": region(runs["first"], left=0.4)})
    card, = out["results"]
    assert card["track_id"] == "split" and card["offset_ms"] == 3200
    assert card["matched_count"] == 1
    assert [c["status"] for c in card["conditions"]] == ["unknown", "unknown", "match"]


def test_roi_02_only_exact_valid_box_is_evidence(archive, tmp_path):
    client, runs, payload = archive
    tracks = tmp_path / "runs" / runs["first"] / "tracks.json"
    tracks.write_text(json.dumps({
        "shared": [[1099, 0.1, 0.2, 0.3, 0.4], [1101, 0.1, 0.2, 0.3, 0.4]],
        "split": [[2100, 0.1, 0.2, 0.3, 0.4], [3200, 0.7, None, 0.8, 0.9]],
        "wrong_track": [[1100, 0.4, 0.1, 0.7, 0.9]],
    }))
    out = search(client, payload)
    assert [card["evidence_id"] for card in out["results"]] == ["d1"]
    assert out["coverage"]["roi"] == {"total": 3, "inside": 1, "outside": 0, "unknown": 2}
    assert out["unknown"] is True


def test_roi_02_keep_overlap_guard_even_if_neighbor_outside_region(archive, tmp_path):
    client, runs, payload = archive
    tracks = tmp_path / "runs" / runs["first"] / "tracks.json"
    data = json.loads(tracks.read_text())
    data["neighbor"] = [[1100, 0.05, 0.1, 0.35, 0.9]]
    tracks.write_text(json.dumps(data))
    out = search(client, {**payload, "roi": region(runs["first"], right=0.15)})
    assert out["coverage"]["roi"]["inside"] == 1
    assert out["unknown"] and not out["results"]


@pytest.mark.parametrize(("pixel", "nearby", "shown"), [
    ((35, 36, 38), False, True),
    ((83, 40, 34), False, False),
    ((35, 36, 38), True, False),
])
def test_dark_top_crop_can_suggest_review_without_counting_as_a_match(archive, tmp_path, monkeypatch, pixel, nearby, shown):
    import cv2
    import numpy as np

    client, runs, payload = archive
    monkeypatch.setattr(FixtureEngine, "parse", lambda *_: [
        ("áo đen", "black upper-body clothing"), ("quần trắng", "white pants"),
    ])
    directory = tmp_path / "runs" / runs["first"]
    tracks = {"shared": [[1100, .1, .1, .3, .8]]}
    if nearby:
        tracks["neighbor"] = [[1100, .22, .1, .42, .8]]
    (directory / "tracks.json").write_text(json.dumps(tracks))
    image = np.full((48, 40, 3), pixel, dtype=np.uint8)
    assert cv2.imwrite(str(directory / "a.jpg"), image)
    with client.app.state.store.connect() as db:
        db.execute("UPDATE observations SET caption=? WHERE evidence_id='a'",
                   ("The person is wearing a dark jacket and blue pants.",))
        db.execute("DELETE FROM caption_details WHERE evidence_id='a'")
    out = search(client, {**payload, "method": "bm25", "query": "tìm người áo đen quần trắng"})
    if shown:
        card, = out["results"]
        assert card["matched_count"] == 0 and card["evidence_id"] == "a"
        assert [c["status"] for c in card["conditions"]] == ["unknown", "mismatch"]
        assert card["conditions"][0]["possible"] is True
    else:
        assert out["results"] == []


@pytest.mark.parametrize("samples", [
    [[1100.01, .1, .1, .2, .3]],  # rounding a different instant would manufacture a match
    [[1100, .1, .1, .2, .3], [1100, .7, .1, .9, .3]],  # conflicting locations
    [[1100, False, .1, .2, .3]],
])
def test_roi_02_ambiguous_or_invalid_samples_never_confirm_position(archive, tmp_path, samples):
    client, runs, payload = archive
    tracks = tmp_path / "runs" / runs["first"] / "tracks.json"
    tracks.write_text(json.dumps({"shared": samples}))
    out = search(client, payload)
    assert out["coverage"]["roi"] == {"total": 3, "inside": 0, "outside": 0, "unknown": 3}
    assert out["unknown"] and not out["results"]


@pytest.mark.parametrize("content", [None, "not JSON", "[]", '{"shared": false}'])
def test_roi_03_missing_or_damaged_tracking_is_unknown(archive, tmp_path, content):
    client, runs, payload = archive
    tracks = tmp_path / "runs" / runs["first"] / "tracks.json"
    if content is None:
        tracks.unlink()
    else:
        tracks.write_text(content)
    out = search(client, payload)
    assert out["coverage"]["roi"] == {"total": 3, "inside": 0, "outside": 0, "unknown": 3}
    assert not out["results"] and out["unknown"]


@pytest.mark.parametrize("patch", [
    {"source_keys": []}, {"source_keys": ["upload:first", "upload:second"]},
    {"source_types": ["upload", "live"]}, {"source_keys": ["upload:missing"]},
    {"source_types": ["live"], "source_keys": ["live:first"]},
    {"source_keys": ["upload:first", "live:first"], "source_types": ["upload", "live"]},
    {"clip_id": "second"}, {"camera": "G336"}, {"area": "admin"},
    {"interpret": True, "query": FULL + " tại camera G336"},
])
def test_roi_03_requires_one_explicit_matching_upload(archive, patch):
    client, _, payload = archive
    assert client.post("/api/search", json={**payload, **patch}).status_code == 422


@pytest.mark.parametrize("patch", [
    {"left": -0.01}, {"top": 1.0}, {"left": 0.8, "right": 0.2}, {"bottom": 1.2},
    {"left": False}, {"right": "NaN"}, {"run_id": ""}, {"x": 0.5},
])
def test_roi_03_reject_invalid_bounds(archive, patch):
    client, _, payload = archive
    data = {**payload, "roi": {**payload["roi"], **patch}}
    assert client.post("/api/search", json=data).status_code == 422


def test_roi_03_nonfinite_coordinate_is_a_client_error(archive):
    client, _, payload = archive
    data = json.dumps(payload).replace('"left": 0', '"left": 1e999')
    result = client.post("/api/search", content=data, headers={"content-type": "application/json"})
    assert result.status_code == 422
    assert "vẽ lại" in result.json()["detail"]


def test_roi_03_preview_and_scope_must_match_published_run(archive):
    client, runs, payload = archive
    assert client.get(f"/media/clip-preview/first?run={runs['second']}").status_code == 409
    assert client.post("/api/search", json={**payload, "roi": region(runs["second"])}).status_code == 409
    out = search(client, {"clip_id": "first", "query": FULL, "method": "exhaustive", "roi": payload["roi"]})
    assert out["scope"]["roi"] == payload["roi"]


def test_roi_03_recheck_run_after_parsing(tmp_path):
    model = FixtureEngine()
    with TestClient(create_app(tmp_path, model, worker=False)) as client:
        store = client.app.state.store
        runs = seed(store)
        parse = model.parse

        def publish_during_parse(query):
            with store.connect() as db:
                db.execute("UPDATE clips SET published_run=NULL WHERE clip_id='first'")
            return parse(query)

        model.parse = publish_during_parse
        response = client.post("/api/search", json={
            "query": FULL, "clip_id": "first", "roi": region(runs["first"]),
        })
        assert response.status_code == 409


@pytest.mark.parametrize("method", ["bm25", "dense", "hybrid", "exhaustive"])
def test_roi_04_filter_before_shortlist_and_per_track_ranking(tmp_path, method):
    with TestClient(create_app(tmp_path, hybrid_fixture.FixtureEngine(), worker=False,
                               embedder=hybrid_fixture.FixtureEmbedder())) as client:
        store = client.app.state.store
        hybrid_fixture.seed(store)
        run = store.clip_visual("pilot-a")["published_run"]
        payload = {
            "query": "áo khoác đỏ, quần xanh dương", "clip_id": "pilot-a",
            "method": method, "debug": True, "shortlist_limit": 1,
        }
        # Warm indexes on the full clip so rows outside the region are indexed too.
        baseline = search(client, payload)
        # Dense and lexical retrieval can favor different observations. Pick
        # the other timestamp of the split track, excluded by the baseline.
        target, x = ("split-red", 0.28) if method == "dense" else ("split-blue", 0.64)
        assert baseline["results"][0]["evidence_id"] != target
        out = search(client, {**payload, "roi": region(run, left=x - 0.05, right=x + 0.05)})
        assert out["trace"]["debug"]["scope"] == [target]
        assert out["trace"]["debug"]["shortlist"] == [target]
        card, = out["results"]
        assert card["evidence_id"] == target
        assert card["matched_count"] == 1
        assert card["roi_point"] == pytest.approx([x, 0.9])
