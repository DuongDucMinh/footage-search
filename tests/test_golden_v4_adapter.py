import importlib.util
import sqlite3
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("golden_v4_adapter", Path(__file__).resolve().parents[1] / "scripts/golden_v4_adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def test_adapter_keeps_unknown_and_unmapped_out_of_binary_labels():
    gold = {"queries": [{"query_id": "q", "query": "áo đen"}], "judgments": [
        {"judgment_id": str(i), "query_id": "q", "video_id": "v", "offset_ms": 1000,
         "review_status": "human_reviewed", "overall_status": status}
        for i, status in enumerate(["match", "mismatch", "unknown", "match"])]}
    mappings = [{"judgment_id": str(i), "video_id": "v", "offset_ms": 1000, "status": "confirmed",
                 "reviewed_by": "human", "run_id": "r", "track_id": str(i), "evidence_id": str(i)}
                for i in range(3)]
    scopes = [{"query_id": "q", "video_id": "v", "clip_id": "v", "area": "benchmark", "reviewed_by": "human"}]
    result = adapter.adapt(gold, mappings, scopes)
    case = result["cases"][0]
    assert case["expected_evidence_ids"] == ["0"]
    assert case["forbidden_full_match_ids"] == ["1"]
    assert case["unknown_evidence_ids"] == ["2"]
    assert case["judged_evidence_ids"] == ["0", "1"]
    assert result["unmapped_judgment_ids"] == ["3"]
    mappings[0]["offset_ms"] = 1001
    with pytest.raises(ValueError, match="exact gold frame"):
        adapter.adapt(gold, mappings, scopes)


def test_snapshot_validation_rejects_other_run_or_clip(tmp_path):
    with sqlite3.connect(tmp_path / 'library.sqlite3') as db:
        db.executescript('''CREATE TABLE clips(clip_id TEXT, published_run TEXT);
        CREATE TABLE runs(run_id TEXT, clip_id TEXT);
        CREATE TABLE observations(evidence_id TEXT, run_id TEXT, track_id TEXT, offset_ms INTEGER);
        INSERT INTO clips VALUES ('v', 'r'); INSERT INTO runs VALUES ('r', 'v');
        INSERT INTO observations VALUES ('e', 'r', 't', 1000);''')
    mappings = [{'status': 'confirmed', 'judgment_id': 'j', 'evidence_id': 'e', 'run_id': 'r',
                 'track_id': 't', 'offset_ms': 1000, 'video_id': 'v'}]
    scopes = [{'video_id': 'v', 'clip_id': 'v'}]
    adapter.validate_snapshot(mappings, scopes, tmp_path)
    mappings[0]['run_id'] = 'other'
    with pytest.raises(ValueError, match='snapshot'):
        adapter.validate_snapshot(mappings, scopes, tmp_path)
