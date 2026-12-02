from io import BytesIO
import json
import sys
from threading import Event
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from filelock import FileLock

from footage_search import worker
from footage_search.app import create_app
from footage_search.captions import parse_caption
from footage_search.models import Ollama, grounded
from footage_search.retrieval import _rule
from footage_search.storage import Store
from footage_search.tracing import Trace
from footage_search.worker import process
from fixture_data import encode_fixture
from hybrid_fixture import FixtureEmbedder, FixtureEngine, load_manifest, seed


@pytest.mark.parametrize(("caption", "quote", "status"), [
    ("A man is wearing a black jacket, black pants, and a black cap with a white logo.",
     "black cap with a white logo", "mismatch"),
    ("A person is seated at a table, wearing a dark green jacket, a dark blue hooded garment, and a white scarf.",
     "white scarf", "unknown"),
    ("A person is wearing a white baseball cap.", "white baseball cap", "match"),
    ("A person is holding a white cap.", "white cap", "unknown"),
    ("A person is wearing a cap with a white logo.", "cap with a white logo", "unknown"),
])
def test_white_hat_requires_color_on_its_own_wearing_fact(caption, quote, status, monkeypatch):
    model = Ollama()
    monkeypatch.setattr(model, "chat", lambda *args: {
        "frame_0": {"criterion_0": {"status": "match", "evidence": quote}},
    })
    row = {"caption": caption, "evidence_id": "frame"}
    assert model.evaluate([("mũ trắng", "white hat")], [row])["frame"][0]["status"] == status
    assert _rule("white hat", parse_caption(caption, "free"))[0] == status


def test_worker_recovery_requires_ownership_and_releases_lock(tmp_path):
    recovered = []
    stopped = Event()
    stopped.set()
    store = SimpleNamespace(root=tmp_path, recover=lambda: recovered.append(True))
    lock = FileLock(tmp_path / "worker.lock")

    with lock.acquire(timeout=0):
        worker.run_worker(store, None, stopped)
    assert recovered == []

    worker.run_worker(store, None, stopped)
    assert recovered == [True]
    with lock.acquire(timeout=0):
        assert lock.is_locked


def test_detector_defaults_to_cpu_on_windows(monkeypatch):
    monkeypatch.setattr(worker.sys, "platform", "win32")
    monkeypatch.delenv("FOOTAGE_DEVICE", raising=False)
    assert worker.detector_device() == "cpu"
    monkeypatch.setenv("FOOTAGE_DEVICE", "0")
    assert worker.detector_device() == "0"


CASES = {case["id"]: case for case in load_manifest()["cases"]}
ALGORITHMS = [
    ("exhaustive", "whole", "en"),
    ("bm25", "whole", "en"), ("bm25", "chunk", "en"),
    ("dense", "whole", "en"), ("dense", "chunk", "en"),
    ("dense", "whole", "vi"), ("dense", "chunk", "vi"),
    ("hybrid", "whole", "en"), ("hybrid", "chunk", "en"),
    ("hybrid", "whole", "vi"), ("hybrid", "chunk", "vi"),
]


def run_case(client, case_id, **overrides):
    case = CASES[case_id]
    request = {
        key: case[key] for key in ("query", "area", "camera", "start", "end") if key in case
    }
    response = client.post("/api/search", json={**request, **overrides})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def pilot(tmp_path):
    engine, embedder = FixtureEngine(), FixtureEmbedder()
    with TestClient(create_app(tmp_path, engine, worker=False, embedder=embedder)) as client:
        seed(client.app.state.store, style="lines")
        yield client, engine, embedder


@pytest.mark.parametrize(("method", "representation", "language"), ALGORITHMS)
def test_retrieval_matrix_preserves_evidence_at_one_moment_ret_01_03(
        pilot, method, representation, language):
    client, _, _ = pilot
    case = CASES["same-frame"]
    payload = run_case(client, "same-frame", method=method, representation=representation,
                       dense_language=language, shortlist_limit=8, verify_limit=8)
    results = payload["results"]
    full = [result["evidence_id"] for result in results
            if result["matched_count"] == result["condition_count"]]
    assert full == case["expected_evidence_ids"]
    assert results[0]["evidence_id"] == "together"
    assert results[0]["offset_ms"] == 1500 and results[0]["camera"] == "A"
    assert all(result["matched_count"] < 2 for result in results
               if result["evidence_id"] in case["forbidden_full_match_ids"])
    hidden = next(result for result in results if result["evidence_id"] == "hidden")
    assert hidden["conditions"][1]["status"] == "unknown"


def test_scope_constraints_precede_retrieval_ret_03(pilot):
    client, _, _ = pilot
    for case_id in ("camera-scope", "time-scope"):
        payload = run_case(client, case_id, method="hybrid", representation="chunk")
        assert [result["evidence_id"] for result in payload["results"]] == CASES[case_id][
            "expected_evidence_ids"]
    cross_source = run_case(client, "split-camera", method="hybrid", representation="chunk")
    assert {item["camera"] for item in cross_source["results"]} == {"A", "B"}
    assert all(item["matched_count"] == 1 for item in cross_source["results"])


@pytest.mark.parametrize("method", ["bm25", "dense", "hybrid"])
def test_synonym_and_background_phone_are_distinct_ret_02_03(pilot, method):
    client, _, _ = pilot
    payload = run_case(client, "synonym-and-background", method=method, representation="chunk",
                       shortlist_limit=8, verify_limit=8)
    evidence_ids = {result["evidence_id"] for result in payload["results"]}
    assert evidence_ids == {"together", "synonym-phone"}


def test_dense_query_uses_requested_language_ret_02(pilot):
    client, _, embedder = pilot
    for language in ("vi", "en"):
        run_case(client, "same-frame", method="dense", representation="chunk", dense_language=language)
    query_inputs = [text for kind, texts in embedder.calls if kind == "query" for text in texts]
    assert "áo khoác đỏ" in query_inputs
    assert "wearing red jacket" in query_inputs
    passages = [text.casefold() for kind, texts in embedder.calls if kind == "passage" for text in texts]
    assert passages and any("red jacket" in text for text in passages)
    assert not any("đỏ" in text for text in passages)


def test_no_verifier_call_for_direct_rules_and_budget_ret_04(pilot):
    client, engine, _ = pilot
    result = run_case(client, "same-frame", method="hybrid", representation="chunk",
                      shortlist_limit=2, verify_limit=0, debug=True)
    assert result["results"][0]["evidence_id"] == "together"
    assert result["results"][0]["matched_count"] == 2
    assert engine.batches == []
    assert result["coverage"]["verification_partial"]


def publish_test_rows(store, clip_id, rows):
    store.add(clip_id, "isolated", "A", clip_id, None, "synthetic")
    job = store.claim()
    observations = [
        {"evidence_id": evidence_id, "track_id": evidence_id,
         "offset_ms": index * 1000, "caption": caption,
         "facts": parse_caption(line, "lines")}
        for index, (evidence_id, caption, line) in enumerate(rows)
    ]
    store.publish(job["run_id"], clip_id, 5000, "full", "{}", "{}", observations)


def test_context_verifier_uses_same_evidence_and_respects_budget_ret_04(tmp_path):
    class PaperBagVerifier:
        def __init__(self):
            self.batches = []

        def parse(self, query):
            return [("cầm túi giấy", "holding paper bag")]

        def evaluate(self, criteria, rows):
            self.batches.append([row["evidence_id"] for row in rows])
            return {
                row["evidence_id"]: [
                    {"label": criteria[0][0], "status": "match", "reason": "made of paper"}
                ]
                for row in rows
            }

    engine = PaperBagVerifier()
    with TestClient(create_app(tmp_path, engine, worker=False)) as client:
        publish_test_rows(client.app.state.store, "bags", [
            ("direct", "Holding a paper bag.", "holding | paper bag"),
            ("ambiguous-1", "Holding a bag. It is made of paper.", "holding | bag"),
            ("ambiguous-2", "Holding a bag. It is made of paper.", "holding | bag"),
        ])
        response = client.post("/api/search", json={
            "area": "isolated", "query": "cầm túi giấy", "method": "bm25",
            "verify_limit": 1, "debug": True,
        })
    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(engine.batches) == 1 and len(engine.batches[0]) == 1
    chosen = engine.batches[0][0]
    assert chosen in {"ambiguous-1", "ambiguous-2"}
    assert {row["evidence_id"] for row in payload["results"]} == {"direct", chosen}
    debug = payload["trace"]["debug"]
    assert debug["qwen"] == [chosen]
    assert set(debug["over_budget"]) == {"ambiguous-1", "ambiguous-2"} - {chosen}
    left_behind = debug["over_budget"][0]
    assert debug["verdicts"][left_behind][0]["status"] == "unknown"
    assert payload["coverage"]["verification_partial"]


def test_other_object_color_cannot_create_false_match_ret_03(tmp_path):
    with TestClient(create_app(tmp_path, FixtureEngine(), worker=False)) as client:
        publish_test_rows(client.app.state.store, "jacket", [
            ("blue-red-buttons", "Wearing a blue jacket with red buttons.",
             "wearing | blue jacket with red buttons"),
        ])
        response = client.post("/api/search", json={
            "area": "isolated", "query": "áo khoác đỏ",
            "method": "bm25", "verify_limit": 0,
        })
    assert response.status_code == 200, response.text
    assert response.json()["results"] == []


def test_non_debug_search_persists_allowlisted_trace_obs_01(pilot, tmp_path):
    client, _, _ = pilot
    payload = run_case(client, "same-frame", method="hybrid", representation="chunk",
                       shortlist_limit=2, verify_limit=0)
    with (tmp_path / "traces.jsonl").open(encoding="utf-8") as stream:
        trace = next(row for line in stream if (row := json.loads(line))["trace_id"] == payload["trace_id"])
    assert trace["operation"] == "search"
    assert trace["status"] == "ok"
    assert trace["elapsed_ms"] >= 0
    assert len(trace["stages_ms"]) >= 4
    assert trace["counts"]
    persisted = json.dumps(trace, ensure_ascii=False)
    assert CASES["same-frame"]["query"] not in persisted
    assert "Holding a smartphone." not in persisted


def test_ollama_prompt_eval_usage_maps_to_trace_obs_01(monkeypatch, tmp_path):
    def reply(request, timeout):
        return BytesIO(json.dumps({
            "message": {"content": "Visible shirt."},
            "prompt_eval_count": 12, "eval_count": 4,
            "total_duration": 2_500_000, "load_duration": 1_500_000,
        }).encode())

    monkeypatch.setattr("footage_search.models.urlopen", reply)
    trace = Trace("fixture")
    with trace.activate():
        assert Ollama().caption("encoded-frame") == "Visible shirt."
    model = trace.write(tmp_path)["model"]
    assert model["calls"] == 1 and model["errors"] == 0
    assert (model["prompt_tokens"], model["output_tokens"]) == (12, 4)
    assert (model["total_duration_ms"], model["load_duration_ms"]) == (2.5, 1.5)


def test_worker_publishes_caption_fallback_and_index_trace_cap_02_obs_01(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    weights = tmp_path / "fixture.pt"
    weights.touch()
    monkeypatch.setenv("FOOTAGE_DETECTOR", str(weights))
    monkeypatch.setenv("FOOTAGE_DEVICE", "cpu")
    monkeypatch.setenv("FOOTAGE_CAPTION_STYLE", "lines")
    monkeypatch.setenv("FOOTAGE_CAPTION_INTERVAL", "60")
    monkeypatch.setenv("FOOTAGE_SEARCH_METHOD", "bm25")

    class FakeTensor(list):
        def int(self):
            return self

        def cpu(self):
            return self

        def tolist(self):
            return list(self)

    class Detector:
        def __init__(self, weights):
            pass

        def track(self, frame, **kwargs):
            return [SimpleNamespace(boxes=SimpleNamespace(
                id=FakeTensor([9]), xyxy=FakeTensor([[20, 20, 180, 100]]),
            ))]

    class InvalidLinesCaption:
        model = "fixture-vlm"

        def caption_variant(self, image, style):
            assert style == "lines" and image
            return "The person is wearing a red jacket. A phone is on the table."

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=Detector))
    store = Store(tmp_path)
    encode_fixture(tmp_path / "test.mp4", "green")
    store.add("format-test", "school", "GTEST", "test.mp4", None, "test.mp4")
    job = store.claim()
    process(store, InvalidLinesCaption(), job, Event())

    clip = store.clips()[0]
    assert clip["status"] == "ready" and clip["published_run"] == job["run_id"]
    observation, = store.observations(job["run_id"])
    assert observation["offset_ms"] == 0 and observation["track_id"] == "9"
    assert observation["caption"] == "wearing a red jacket"
    assert "phone" not in " ".join(fact["description"] for fact in observation["facts"])
    trace = json.loads((tmp_path / "traces.jsonl").read_text(encoding="utf-8"))
    assert trace["operation"] == "ingest" and trace["status"] == "ok"
    assert trace["settings"]["run_id"] == job["run_id"]
    assert trace["counts"]["caption_format_errors"] == 1
    assert trace["counts"]["observations"] == 1
    assert {"transcode", "detection_tracking", "caption", "parse_chunk", "bm25_index", "publish"} <= (
        trace["stages_ms"].keys()
    )


@pytest.mark.parametrize(("style", "raw"), [
    ("free", "The person is wearing a red jacket. They are holding a paper bag. "
             "A phone is on the table. No hat is visible. The shoes are occluded."),
    ("lines", "wearing | red jacket\nholding | paper bag\n"
              "holding | phone on a table\nwearing | no hat\nwearing | possibly blue shoes"),
    ("json", json.dumps({"facts": [
        {"relation": "wearing", "description": "red jacket"},
        {"relation": "holding", "description": "paper bag"},
        {"relation": "holding", "description": "phone on a table"},
        {"relation": "wearing", "description": "no hat"},
        {"relation": "wearing", "description": "possibly blue shoes"},
    ]})),
])
def test_caption_parsers_keep_visible_person_facts_cap_01_02(style, raw):
    facts = parse_caption(raw, style)
    assert [(fact["relation"], fact["description"].removeprefix("a ")) for fact in facts] == [
        ("wearing", "red jacket"), ("holding", "paper bag"),
    ]
    assert all(fact["excerpt"] for fact in facts)


@pytest.mark.parametrize(("style", "raw"), [
    ("lines", "The person is wearing a red jacket."),
    ("lines", "wearing | red jacket | unexpected extra field"),
    ("lines", "placed | paper bag"),
    ("json", '{"facts":[{"relation":"wearing"}]}'),
])
def test_malformed_structured_caption_is_detected_cap_02(style, raw):
    with pytest.raises(ValueError):
        parse_caption(raw, style)


def test_legacy_caption_does_not_take_items_from_another_person_cap_01_ret_03():
    facts = parse_caption("The man is wearing a blue shirt. "
                          "The man is standing beside a woman holding a smartphone.", "free")
    assert [(fact["relation"], fact["description"]) for fact in facts] == [("wearing", "a blue shirt")]


def test_caption_retains_hoodie_but_not_object_resting_on_lap():
    facts = parse_caption(
        "The person is seated in a chair, wearing a pink sweatshirt with a hood. "
        "They are holding a smartphone and glasses resting on their lap.",
        "free",
    )
    assert _rule("pink hoodie", facts)[0] == "match"
    assert _rule("holding glasses", facts)[0] == "unknown"
    assert _rule("holding a phone", facts)[0] == "match"


def test_visible_outer_garment_keeps_its_color_when_inner_garment_differs():
    facts = parse_caption("The person is wearing a purple coat and a white shirt underneath. "
                          "They are wearing a black cap, and a small object is visible on the chair.", "free")
    for condition in ("purple upper-body clothing", "white shirt"):
        assert _rule(condition, facts)[0] == "match"
    assert _rule("wearing a small object", facts)[0] == "unknown"


@pytest.mark.parametrize(("evidence", "reported", "expected"), [
    ("dark pants", "match", "unknown"),
    ("dark pants", "mismatch", "unknown"),
    ("dark shorts", "match", "unknown"),
    ("dark shorts", "mismatch", "mismatch"),
    ("long gray trousers", "match", "match"),
])
def test_qwen_verdict_requires_evidence_of_requested_pants_length(evidence, reported, expected):
    verdict = grounded("quần dài", {"status": reported, "evidence": evidence},
                       f"They wear {evidence}.", "long pants")
    assert verdict["status"] == expected
