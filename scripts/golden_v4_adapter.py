#!/usr/bin/env python3
"""Build benchmark cases solely from explicitly reviewed, same-frame mappings."""
import argparse
import json
import sqlite3
from collections import defaultdict
from pathlib import Path


def validate_snapshot(mappings, scopes, library):
    uri = (library / 'library.sqlite3').resolve().as_uri() + '?mode=ro'
    with sqlite3.connect(uri, uri=True) as db:
        db.row_factory = sqlite3.Row
        for m in mappings:
            if m.get('status') != 'confirmed':
                continue
            row = db.execute('''SELECT o.track_id, o.offset_ms, r.clip_id, c.published_run
                                FROM observations o JOIN runs r USING (run_id)
                                JOIN clips c ON c.clip_id = r.clip_id
                                WHERE o.evidence_id = ? AND o.run_id = ?''',
                             (m['evidence_id'], m['run_id'])).fetchone()
            if (row is None or row['track_id'] != m['track_id'] or row['offset_ms'] != m['offset_ms']
                    or row['published_run'] != m['run_id']
                    or not any(s['video_id'] == m['video_id'] and s['clip_id'] == row['clip_id'] for s in scopes)):
                raise ValueError(f"Mapping does not match published snapshot: {m['judgment_id']}")


def adapt(gold, mappings, scopes):
    judgments = {j["judgment_id"]: j for j in gold["judgments"]}
    queries = {q["query_id"]: q for q in gold["queries"]}
    if len(judgments) != len(gold["judgments"]) or len(queries) != len(gold["queries"]):
        raise ValueError("Duplicate judgment or query ID")
    by_case = defaultdict(list)
    seen = set()
    for item in mappings:
        jid = item["judgment_id"]
        if jid not in judgments or jid in seen:
            raise ValueError(f"Unknown or duplicate judgment: {jid}")
        seen.add(jid)
        j = judgments[jid]
        if item.get("status") != "confirmed":
            continue
        if (j.get("review_status") != "human_reviewed" or not item.get("reviewed_by")
                or not item.get("run_id") or not item.get("track_id") or not item.get("evidence_id")
                or item.get("video_id") != j["video_id"]
                or item.get("offset_ms") != j["offset_ms"]):
            raise ValueError(f"Mapping requires human review at the exact gold frame: {jid}")
        by_case[(j["query_id"], j["video_id"])].append((j, item))
    cases = []
    for scope in scopes:
        qid, video = scope["query_id"], scope["video_id"]
        if qid not in queries or not scope.get("reviewed_by") or not scope.get("clip_id") or not scope.get("area"):
            raise ValueError("Each scope requires a reviewed query, clip and area")
        case = {"id": f"{qid}--{video}", "query": queries[qid]["query"],
                "area": scope["area"], "clip_id": scope["clip_id"],
                "expected_evidence_ids": [], "forbidden_full_match_ids": [],
                "unknown_evidence_ids": [], "judged_evidence_ids": []}
        for j, item in by_case[(qid, video)]:
            eid = item["evidence_id"]
            status = j["overall_status"]
            key = {"match": "expected_evidence_ids", "mismatch": "forbidden_full_match_ids",
                   "unknown": "unknown_evidence_ids"}.get(status)
            if key is None:
                raise ValueError(f"Invalid status: {status}")
            case[key].append(eid)
            if status != "unknown":
                case["judged_evidence_ids"].append(eid)
        groups = [set(case[k]) for k in ("expected_evidence_ids", "forbidden_full_match_ids", "unknown_evidence_ids")]
        if any(groups[i] & groups[j] for i in range(3) for j in range(i)):
            raise ValueError(f"Conflicting evidence labels in {case['id']}")
        cases.append(case)
    if len({c['id'] for c in cases}) != len(cases):
        raise ValueError("Duplicate scope")
    return {"cases": cases, "unmapped_judgment_ids": sorted(set(judgments) - {
        m['judgment_id'] for m in mappings if m.get('status') == 'confirmed'})}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("gold", type=Path)
    parser.add_argument("mappings", type=Path)
    parser.add_argument("scopes", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--library", type=Path, required=True)
    args = parser.parse_args()
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))
    mappings, scopes = read(args.mappings), read(args.scopes)
    validate_snapshot(mappings, scopes, args.library)
    args.output.write_text(json.dumps(adapt(read(args.gold), mappings, scopes),
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
