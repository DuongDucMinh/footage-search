#!/usr/bin/env python3
"""Rescore saved rows after human review; refuse conflicting or foreign labels."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

adapter = module('golden_adapter', ROOT / 'golden_v4_adapter.py')
benchmark = module('benchmark_hybrid', ROOT / 'benchmark-hybrid.py')


def rescore(gold, mappings, pool, original, rows, library):
    cases = {c['id']: c for c in original['cases']}
    scopes = [{'query_id': cid.split('--', 1)[0], 'video_id': c['clip_id'],
               'clip_id': c['clip_id'], 'area': c['area'], 'reviewed_by': 'experimental_scope'}
              for cid, c in cases.items()]
    adapter.validate_snapshot(mappings, scopes, library)
    mapped = adapter.adapt(gold, mappings, scopes)
    cases = {c['id']: c for c in mapped['cases']}
    for case in cases.values():
        case['pool_positive_evidence_ids'] = []
    shown = {(r['case_id'], card['evidence_id']) for r in rows if not r.get('error')
             for card in r.get('results', [])[:5]}
    seen = set()
    for label in pool:
        key = (label['case_id'], label['evidence_id'])
        if key in seen or key not in shown or not label.get('reviewed_by') or label['status'] not in ('match', 'mismatch', 'unknown'):
            raise ValueError(f'Invalid pool judgment: {key}')
        seen.add(key)
        case = cases[key[0]]
        status_keys = {'match': 'pool_positive_evidence_ids', 'mismatch': 'forbidden_full_match_ids', 'unknown': 'unknown_evidence_ids'}
        target = status_keys[label['status']]
        if (any(key[1] in case[k] for k in status_keys.values() if k != target)
                or (label['status'] != 'match' and key[1] in case['expected_evidence_ids'])):
            raise ValueError(f'Conflicting gold and pool labels: {key}')
        if key[1] not in case[target]:
            case[target].append(key[1])
        if label['status'] != 'unknown' and key[1] not in case['judged_evidence_ids']:
            case['judged_evidence_ids'].append(key[1])
    output = []
    for row in rows:
        row = dict(row)
        if not row.get('error'):
            row.update(benchmark.rank_metrics(row, cases[row['case_id']], 5))
        output.append(row)
    return output, mapped['unmapped_judgment_ids']


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for name in ('gold', 'mappings', 'pool', 'manifest', 'rows', 'library', 'output'):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    read = lambda p: json.loads(p.read_text(encoding='utf-8'))
    rows = [json.loads(line) for line in a.rows.read_text().splitlines() if line]
    result, unmapped = rescore(read(a.gold), read(a.mappings), read(a.pool), read(a.manifest), rows, a.library)
    a.output.mkdir(parents=True, exist_ok=False)
    (a.output / 'rows.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in result))
    (a.output / 'unmapped.json').write_text(json.dumps(unmapped, ensure_ascii=False, indent=2) + '\n')
