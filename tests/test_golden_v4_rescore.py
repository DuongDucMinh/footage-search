import importlib.util
import sqlite3
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('rescore', Path(__file__).resolve().parents[1] / 'scripts/golden_v4_rescore.py')
rescore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rescore)


def test_rescore_pool_excludes_unknown_and_rejects_conflict(tmp_path):
    with sqlite3.connect(tmp_path / 'library.sqlite3') as db:
        db.executescript('''CREATE TABLE clips(clip_id TEXT, published_run TEXT);
        CREATE TABLE runs(run_id TEXT, clip_id TEXT);
        CREATE TABLE observations(evidence_id TEXT, run_id TEXT, track_id TEXT, offset_ms INTEGER);
        INSERT INTO clips VALUES ('v', 'r'); INSERT INTO runs VALUES ('r', 'v');
        INSERT INTO observations VALUES ('e', 'r', 't', 1000);''')
    gold = {'queries': [{'query_id': 'q', 'query': 'áo đen'}], 'judgments': [
        {'judgment_id': 'j', 'query_id': 'q', 'video_id': 'v', 'offset_ms': 1000,
         'review_status': 'human_reviewed', 'overall_status': 'match'}]}
    mappings = [{'status': 'confirmed', 'judgment_id': 'j', 'video_id': 'v', 'reviewed_by': 'human',
                 'evidence_id': 'e', 'run_id': 'r', 'track_id': 't', 'offset_ms': 1000}]
    manifest = {'cases': [{'id': 'q--v', 'query': 'áo đen', 'clip_id': 'v', 'area': 'benchmark'}]}
    rows = [{'case_id': 'q--v', 'variant': 'bm25/chunk', 'results': [
        {'evidence_id': 'e', 'matched_count': 1, 'condition_count': 1},
        {'evidence_id': 'u', 'matched_count': 1, 'condition_count': 1}]}]
    pool = [{'case_id': 'q--v', 'evidence_id': 'u', 'status': 'unknown', 'reviewed_by': 'human'}]
    scored, unmapped = rescore.rescore(gold, mappings, pool, manifest, rows, tmp_path)
    assert scored[0]['full_match_precision_at_k'] == 1
    assert scored[0]['full_match_unresolved_at_k'] == 1
    assert unmapped == []
    pool[0]['status'] = 'match'
    scored, _ = rescore.rescore(gold, mappings, pool, manifest, rows, tmp_path)
    assert scored[0]['expected_count'] == 1
    assert scored[0]['full_match_correct_at_k'] == 2
    pool[0].update(evidence_id='e', status='mismatch')
    with pytest.raises(ValueError, match='Conflicting'):
        rescore.rescore(gold, mappings, pool, manifest, rows, tmp_path)
