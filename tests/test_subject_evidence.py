import json

import pytest
from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.models import Ollama, grounded
from hybrid_fixture import FixtureEmbedder


@pytest.mark.parametrize(("caption", "quote"), [
    ("A man is sitting on a couch.", "A man"),
    ("A woman is sitting on a couch.", "A woman"),
    ("A person is seen from behind.", "A person"),
    ("A young woman wears a red dress.", "A young woman"),
    ("A person stands next to a little girl.", "a little girl"),
    ("A little girl may be visible in the background.", "A little girl"),
    ("A little girl is standing in front of the target person.", "A little girl"),
    ("A little girl wearing a red dress stands beside the target person.", "A little girl"),
    ("A girl wears a red dress.", "A girl"),
])
def test_child_criterion_rejects_unconfirmed_subject(caption, quote):
    assert grounded("bé gái", {"status": "match", "evidence": quote}, caption, "girl") == {
        "label": "bé gái", "status": "unknown", "reason": None,
    }


def test_child_criterion_accepts_explicit_target_with_participial_phrase():
    result = grounded("bé gái", {"status": "match", "evidence": "little girl"},
                      "The target person is a little girl wearing a red dress.", "little girl")
    assert result == {"label": "bé gái", "status": "match", "reason": "little girl"}


@pytest.mark.parametrize(("label", "english"), [
    ("váy đỏ", "girl"),
    ("bé gái mặc váy đỏ", "little girl wearing a red dress"),
    ("bé gái", "little girl wearing a red dress"),
])
def test_subject_evidence_does_not_satisfy_a_different_or_compound_criterion(label, english):
    result = grounded(label, {"status": "match", "evidence": "little girl"},
                      "A little girl is wearing a blue dress.", english)
    assert result == {"label": label, "status": "unknown", "reason": None}


def test_small_bag_is_not_a_subject_descriptor():
    result = grounded("cầm túi bé", {"status": "match", "evidence": "small bag"},
                      "A person is holding a small bag.", "holding a small bag")
    assert result == {"label": "cầm túi bé", "status": "match", "reason": "small bag"}


@pytest.mark.parametrize("method", ["exhaustive", "bm25", "dense", "hybrid"])
def test_search_requires_same_frame_subject_evidence(tmp_path, monkeypatch, method):
    engine = Ollama()

    def chat(_, prompt, _schema):
        if prompt == "bé gái mặc váy đỏ":
            return {"criteria": [{"vi": "bé gái", "en": "girl"}, {"vi": "váy đỏ", "en": "red dress"}]}
        frames = json.loads(prompt)["observations"]
        return {
            frame: {
                "criterion_0": {"status": "match", "evidence": caption.split(" is wearing")[0]},
                "criterion_1": {"status": "match", "evidence": "red dress"},
            } for frame, caption in frames.items()
        }

    monkeypatch.setattr(engine, "chat", chat)
    with TestClient(create_app(tmp_path, engine, worker=False, embedder=FixtureEmbedder())) as client:
        store = client.app.state.store
        store.add("clip", "school", "G421", "fixture.mp4", None, "synthetic")
        run = store.claim()
        store.publish(run["run_id"], "clip", 5000, "full", "{}", "{}", [
            {"evidence_id": "adult", "track_id": "1", "offset_ms": 1000,
             "caption": "A man is wearing a dark shirt."},
            {"evidence_id": "red", "track_id": "2", "offset_ms": 2000,
             "caption": "A woman is wearing a red dress. A little girl sits nearby."},
            {"evidence_id": "split", "track_id": "2", "offset_ms": 2500,
             "caption": "A little girl is standing. She is wearing a blue dress."},
            {"evidence_id": "full", "track_id": "3", "offset_ms": 3000,
             "caption": "A little girl is standing. She is wearing a red dress."},
        ])
        run_dir = tmp_path / "runs" / run["run_id"]
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "tracks.json").write_text(json.dumps({
            "1": [[1000, .04, .1, .16, .9]],
            "2": [[2000, .22, .1, .34, .9], [2500, .22, .1, .34, .9]],
            "3": [[3000, .40, .1, .52, .9]],
        }), encoding="utf-8")
        response = client.post("/api/search", json={
            "query": "bé gái mặc váy đỏ", "camera": "G421", "method": method,
            "representation": "whole",
        })

    assert response.status_code == 200, response.text
    payload = response.json()
    # A track can show either partial frame when tied. Only the same-frame hit is full.
    full = [result for result in payload["results"] if result["matched_count"] == 2]
    assert [(row["evidence_id"], row["offset_ms"], row["camera"]) for row in full] == [("full", 3000, "G421")]
    assert not any(row["evidence_id"] == "adult" for row in payload["results"])
    for row in payload["results"]:
        if row["evidence_id"] == "red":
            assert row["conditions"][0] == {"label": "bé gái", "status": "unknown", "reason": None}
