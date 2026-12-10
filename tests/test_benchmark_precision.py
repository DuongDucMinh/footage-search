import importlib.util
from pathlib import Path


spec = importlib.util.spec_from_file_location("benchmark_hybrid", Path(__file__).resolve().parents[1] / "scripts/benchmark-hybrid.py")
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


def test_full_match_precision_excludes_partial_unknown_and_unjudged():
    def card(evidence_id, matched):
        return {"evidence_id": evidence_id, "matched_count": matched, "condition_count": 2}

    case = {"expected_evidence_ids": ["positive", "partial"],
            "forbidden_full_match_ids": ["negative"],
            "judged_evidence_ids": ["positive", "partial", "negative", "unknown"]}
    row = {"results": [card("positive", 2), card("partial", 1), card("negative", 2),
                       card("unknown", 2), card("unjudged", 2)], "variant": "bm25"}
    metrics = benchmark.rank_metrics(row, case, 5)
    assert metrics["full_match_precision_at_k"] == 0.5
    assert metrics["full_match_judged_at_k"] == 2
    assert metrics["full_match_unresolved_at_k"] == 2


def test_full_match_precision_without_resolved_claims_is_undefined():
    row = {"results": [{"evidence_id": "unknown", "matched_count": 1, "condition_count": 1}],
           "variant": "bm25"}
    assert benchmark.rank_metrics(row, {}, 5)["full_match_precision_at_k"] is None
