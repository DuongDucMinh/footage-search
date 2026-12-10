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
from footage_search.retrieval import _rule, canonical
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


def test_hair_color_caption_is_indexed_and_blond_matches_yellow_only_for_hair():
    facts = parse_caption("The person has blond hair.", "free")
    assert facts == [{"relation": "appearance", "description": "blond hair",
                      "excerpt": "The person has blond hair."}]
    assert _rule("yellow hair", facts)[0] == "match"
    assert canonical("blond hair") == canonical("yellow hair")
    assert canonical("blond jacket") != canonical("yellow jacket")


@pytest.mark.parametrize(("caption", "expected"), [
    ("The person is blonde.", "blond hair"),
    ("The person’s hair is blonde.", "blonde hair"),
    ("The person hair is blond.", "blond hair"),
    ("The person has blonde hair and light skin.", "blonde hair and light skin"),
])
def test_common_target_hair_caption_forms_are_parsed(caption, expected):
    facts = parse_caption(caption, "free")
    assert len(facts) == 1
    assert facts[0]["relation"] == "appearance"
    assert facts[0]["description"] == expected


@pytest.mark.parametrize(("caption", "query", "expected"), [
    ("The person has blonde hair.", "yellow hair", "match"),
    ("The person has brown hair.", "yellow hair", "mismatch"),
    ("The person has a light skin tone.", "light skin", "match"),
    ("The person has a dark skin tone.", "light skin", "mismatch"),
    ("The person is wearing a yellow jacket.", "yellow hair", "unknown"),
    ("The person wears a black jacket.", "yellow hair", "unknown"),
])
def test_appearance_queries_keep_attribute_and_object_together(caption, query, expected):
    assert _rule(query, parse_caption(caption, "free"))[0] == expected


def test_caption_does_not_import_hair_from_nearby_person():
    caption = "The person is standing near a woman with blond hair."
    facts = parse_caption(caption, "free")
    assert facts == []
    assert _rule("yellow hair", facts)[0] == "unknown"


def test_search_does_not_use_overlapping_person_crop_as_match_and_selects_clearer_evidence(tmp_path, monkeypatch):
    class BlackPantsEngine:
        model = text_model = "fixture-vlm"

        def __init__(self):
            self.evaluated = []

        def parse(self, query):
            assert query == "người mặc quần đen"
            return [("quần đen", "black pants")]

        def evaluate(self, criteria, rows):
            self.evaluated.extend(row["evidence_id"] for row in rows)
            return {row["evidence_id"]: [{"label": criteria[0][0],
                     "status": "match", "reason": "black pants"}] for row in rows}

    engine = BlackPantsEngine()
    with TestClient(create_app(tmp_path, engine, worker=False)) as client:
        store = client.app.state.store
        store.add("mall", "Mall", "Mall1", "mall.mp4", None, "synthetic")
        job = store.claim()
        rows = [
            {"evidence_id": "overlap", "track_id": "6", "offset_ms": 16333,
             "caption": "wearing | black pants",
             "facts": parse_caption("wearing | black pants", "lines")},
            {"evidence_id": "clear", "track_id": "6", "offset_ms": 34333,
             "caption": "wearing | black pants",
             "facts": parse_caption("wearing | black pants", "lines")},
        ]
        store.publish(job["run_id"], "mall", 50000, "full", "{}", "{}", rows)
        run_dir = tmp_path / "runs" / job["run_id"]
        run_dir.mkdir(parents=True)
        (run_dir / "tracks.json").write_text(json.dumps({
            "6": [[16333, .73, .64, .94, .99], [34333, .60, .18, .70, .69]],
            "5": [[16333, .67, .29, .85, .96]],
        }))
        (run_dir / "video.mp4").write_bytes(b"fixture video")
        response = client.post("/api/search", json={"area": "Mall", "camera": "Mall1",
            "query": "người mặc quần đen", "method": "exhaustive"})
        selected = response.json()["results"][0]
        details = client.get(f"/api/evidence/{job['run_id']}/clear")
        scene_offsets = []

        def scene_snapshot(source, output, offset_ms):
            scene_offsets.append(offset_ms)
            output.write_bytes(b"fixture evidence image")
            return True

        monkeypatch.setattr("footage_search.app.snapshot", scene_snapshot)
        scene = client.get(f"/media/scene/{job['run_id']}/clear")
        video = client.get(selected["media_url"])

    assert response.status_code == 200, response.text
    result = response.json()
    assert [(item["evidence_id"], item["offset_ms"]) for item in result["results"]] == [
        ("clear", 34333)]
    assert result["results"][0]["conditions"][0]["status"] == "match"
    assert result["unknown"] is True
    assert engine.evaluated == ["clear"]
    assert selected["thumbnail_url"] == f"/media/evidence/{job['run_id']}/clear"
    assert selected["media_url"] == f"/media/video/{job['run_id']}"
    assert details.status_code == 200
    assert [frame["evidence_id"] for frame in details.json()["frames"]] == ["clear"]
    assert details.json()["frames"][0]["offset_ms"] == 34333
    assert scene.status_code == 200 and scene.content == b"fixture evidence image"
    assert scene_offsets == [34333]
    assert video.status_code == 200 and video.content == b"fixture video"


def test_search_without_tracking_metadata_preserves_legacy_evidence_and_coverage(tmp_path):
    class BlackPantsEngine:
        model = text_model = "fixture-vlm"

        def parse(self, query):
            return [("quần đen", "black pants")]

        def evaluate(self, criteria, rows):
            return {row["evidence_id"]: [{"label": criteria[0][0],
                    "status": "match", "reason": "black pants"}] for row in rows}

    with TestClient(create_app(tmp_path, BlackPantsEngine(), worker=False)) as client:
        store = client.app.state.store
        store.add("legacy", "Mall", "Mall1", "legacy.mp4", None, "synthetic")
        job = store.claim()
        store.publish(job["run_id"], "legacy", 50000, "full", "{}", "{}", [
            {"evidence_id": "legacy-a", "track_id": "7", "offset_ms": 12000,
             "caption": "wearing | black pants",
             "facts": parse_caption("wearing | black pants", "lines")},
        ])
        run_dir = tmp_path / "runs" / job["run_id"]
        run_dir.mkdir(parents=True)
        (run_dir / "video.mp4").write_bytes(b"legacy fixture video")
        (run_dir / "legacy-a.preview.jpg").write_bytes(b"legacy fixture preview")
        # Intentionally omit tracks.json to cover older runs without box metadata.
        response = client.post("/api/search", json={"area": "Mall", "camera": "Mall1",
            "query": "người mặc quần đen", "method": "exhaustive"})

    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload["results"]) == 1
    assert payload["results"][0]["conditions"][0]["status"] == "match"
    assert payload["unknown"] is True  # Upload search is complete; federated live source is unavailable.
    assert payload["coverage"]["searched"] == 1
    assert payload["source_coverage"]["upload"]["state"] == "complete"


@pytest.mark.parametrize("description", ["short blond hair", "a light skin tone", "a beard"])
def test_visible_appearance_descriptions_are_parsed(description):
    facts = parse_caption(f"The person has {description}.", "free")
    assert len(facts) == 1
    assert facts[0]["relation"] == "appearance"
    assert facts[0]["description"] == description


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
    run_dir = store.root / "runs" / job["run_id"]
    run_dir.mkdir(parents=True, exist_ok=True)
    tracks = {}
    for index, row in enumerate(observations):
        left = 0.04 + index * 0.18
        tracks[str(row["track_id"])] = [[row["offset_ms"], left, 0.1, left + 0.12, 0.9]]
    (run_dir / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")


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


def test_appearance_caption_searches_at_its_own_evidence_api_ret_01(tmp_path):
    class AppearanceEngine(FixtureEngine):
        def parse(self, query):
            if query == "tìm người tóc vàng":
                return [("tóc vàng", "yellow hair")]
            if query == "tìm người da sáng":
                return [("da sáng", "light skin")]
            raise AssertionError(query)

    with TestClient(create_app(tmp_path, AppearanceEngine(), worker=False)) as client:
        publish_test_rows(client.app.state.store, "appearance", [
            ("blonde", "The person is blonde.", "appearance | blond hair"),
            ("brown", "The person's hair is brown.", "appearance | brown hair"),
            ("light-skin", "The person has light skin tone.", "appearance | light skin tone"),
            ("yellow-jacket", "The person wears a yellow jacket.", "wearing | yellow jacket"),
        ])
        hair = client.post("/api/search", json={"area": "isolated", "query": "tìm người tóc vàng",
                                                "method": "bm25", "representation": "chunk",
                                                "verify_limit": 0})
        skin = client.post("/api/search", json={"area": "isolated", "query": "tìm người da sáng",
                                                "method": "bm25", "representation": "chunk",
                                                "verify_limit": 0})
    assert hair.status_code == skin.status_code == 200
    assert [(row["evidence_id"], row["conditions"][0]["status"])
            for row in hair.json()["results"]] == [("blonde", "match")]
    assert [(row["evidence_id"], row["conditions"][0]["status"])
            for row in skin.json()["results"]] == [("light-skin", "match")]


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


@pytest.mark.parametrize(("caption", "status"), [
    ("The person is wearing a white shirt and black pants.", "match"),
    ("The person is wearing white trousers.", "match"),
    ("The person is wearing a red shirt and carrying a white bag.", "unknown"),
    ("The person is wearing a black cap with a white logo.", "unknown"),
    ("The person is wearing a red shirt with white stripes.", "unknown"),
    ("The person is wearing a blue shirt; their pants are hidden.", "unknown"),
])
def test_generic_white_clothing_requires_white_garment_ret_03(caption, status):
    verdict, _, _ = _rule("wearing white clothing", parse_caption(caption, "free"))
    assert verdict == status


def test_generic_clothing_does_not_replace_holding_or_all_white_ret_03():
    facts = parse_caption("The person is wearing a white shirt and black pants.", "free")
    assert _rule("holding white clothing", facts)[0] == "unknown"
    assert _rule("wearing all white clothing", facts)[0] == "unknown"


@pytest.mark.parametrize("method", ["bm25", "hybrid"])
def test_generic_white_clothing_search_returns_own_frame_ret_01_03(tmp_path, method):
    class WhiteClothingEngine(FixtureEngine):
        def parse(self, query):
            return [("mặc đồ trắng", "wearing white clothing")]

    with TestClient(create_app(tmp_path, WhiteClothingEngine(), worker=False,
                               embedder=FixtureEmbedder())) as client:
        seed(client.app.state.store, style="lines")
        response = client.post("/api/search", json={"query": "tìm người mặc đồ trắng",
                                                      "area": "school", "method": method})
        assert response.status_code == 200
        results = response.json()["results"]
        assert [(item["evidence_id"], item["offset_ms"]) for item in results] == [("background-phone", 5500)]
        assert results[0]["conditions"][0]["status"] == "match"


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
