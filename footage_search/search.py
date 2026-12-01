from __future__ import annotations

from datetime import datetime, timedelta
from fractions import Fraction
from time import monotonic

from footage_search.retrieval import SearchOptions, default_embedder, retrieve, verify
from footage_search.tracing import Trace


def parse_date(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Giờ ghi cần kèm múi giờ hoặc độ lệch UTC.")
    return parsed


class UnsupportedQuery(ValueError):
    pass


def _sort_key(result):
    return (
        -Fraction(result["matched_count"], result["condition_count"]),
        sum(item["status"] == "mismatch" for item in result["conditions"]),
        result["camera"], result["clip_id"], result["offset_ms"], result["evidence_id"],
    )


def _scope(store, area, camera, clip_id, start, end):
    clips = [
        clip for clip in store.clips()
        if clip["area"] == area
        and (not camera or clip["camera"] == camera)
        and (not clip_id or clip["clip_id"] == clip_id)
    ]
    coverage = {
        "selected": len(clips), "searched": 0, "cameras": 0, "pending": 0,
        "failed": 0, "missing_time": 0, "outside_time": 0, "partial": 0,
    }
    contexts = {}
    observations = []
    searched_cameras = set()

    for clip in clips:
        if not clip["published_run"]:
            coverage["failed" if clip["status"] == "error" else "pending"] += 1
            continue
        recorded = parse_date(clip["recorded_at"])
        if (start or end) and recorded is None:
            coverage["missing_time"] += 1
            continue
        if recorded is not None:
            finished = recorded + timedelta(milliseconds=clip["duration_ms"])
            if (start and finished < start) or (end and recorded > end):
                coverage["outside_time"] += 1
                continue
        coverage["searched"] += 1
        coverage["partial"] += clip["coverage"] != "full"
        searched_cameras.add(clip["camera"])
        contexts[clip["published_run"]] = (clip, recorded)
        for row in store.observations(clip["published_run"]):
            mark = recorded + timedelta(milliseconds=row["offset_ms"]) if recorded else None
            if (start and mark < start) or (end and mark > end):
                continue
            observations.append(row)

    coverage["cameras"] = len(searched_cameras)
    return coverage, contexts, observations


def search(store, engine, query, area, camera=None, clip_id=None, start=None, end=None, *,
           options=None, embedder=None, criteria=None):
    options = options or SearchOptions()
    trace = Trace(
        "search", method=options.method, representation=options.representation,
        dense_language=options.dense_language, shortlist_limit=options.shortlist_limit,
        verify_limit=options.verify_limit, criteria_provided=criteria is not None,
    )
    if options.debug:
        trace.data["debug"] = {}
    try:
        with trace.activate():
            result = _search(
                store, engine, query, area, camera, clip_id, start, end,
                options, embedder, criteria, trace,
            )
    except Exception as exc:
        trace.write(getattr(store, "root", None), exc)
        raise
    result["trace_id"] = trace.data["trace_id"]
    result["trace"] = trace.write(getattr(store, "root", None))
    return result


def _search(store, engine, query, area, camera, clip_id, start, end, options, embedder, criteria, trace):
    with trace.measure("scope"):
        coverage, contexts, observations = _scope(store, area, camera, clip_id, start, end)
    trace.data["counts"].update(
        clips_selected=coverage["selected"], clips_searched=coverage["searched"],
        observations_scoped=len(observations),
    )
    if options.debug:
        trace.data["debug"]["scope"] = [row["evidence_id"] for row in observations]
    criteria = criteria if coverage["searched"] else []
    ranked = {}
    unknown = False
    if coverage["searched"]:
        with trace.measure("parse_query"):
            if criteria is None:
                criteria = engine.parse(query)
        if not criteria:
            raise UnsupportedQuery("Hãy mô tả đặc điểm nhìn thấy tại một thời điểm.")
        if options.debug:
            trace.data["debug"]["criteria"] = criteria
        if options.method == "exhaustive":
            rows = observations
            with trace.measure("verify"):
                verdicts = engine.evaluate(criteria, rows)
            trace.data["counts"]["qwen_selected"] = len(rows)
            if options.debug:
                ids = [row["evidence_id"] for row in rows]
                trace.data["debug"].update(shortlist=ids, qwen=ids)
        else:
            if embedder is None and options.method in ("dense", "hybrid"):
                embedder = default_embedder()
            rows = retrieve(store, observations, criteria, options, embedder, trace)
            with trace.measure("verify"):
                verdicts, over_budget = verify(engine, rows, criteria, options, trace)
            coverage["verification_partial"] = len(rows) < len(observations) or over_budget
        trace.data["counts"].update(conditions=len(criteria), shortlist=len(rows))
        if options.debug:
            trace.data["debug"]["verdicts"] = verdicts
        with trace.measure("rank_results"):
            ranked, unknown = _rank(rows, contexts, criteria, verdicts)
        if options.debug:
            debug = trace.data["debug"]
            matched = {result["evidence_id"] for result in ranked.values()}
            shortlist = set(debug["shortlist"])
            retrieved = set(debug.get("retrieved", shortlist))
            debug["drop_reasons"] = {
                evidence_id: (
                    "below_shortlist" if evidence_id in retrieved else "unretrieved"
                ) for evidence_id in debug["scope"] if evidence_id not in shortlist
            }
            for evidence_id in shortlist - matched:
                debug["drop_reasons"][evidence_id] = (
                    "lower_rank_same_track"
                    if any(value["status"] == "match" for value in verdicts[evidence_id])
                    else "verification_budget" if evidence_id in debug.get("over_budget", [])
                    else "no_confirmed_match"
                )
    trace.data["counts"]["result_tracks"] = len(ranked)
    return {
        "criteria": [label for label, _ in criteria],
        "results": sorted(ranked.values(), key=_sort_key),
        "coverage": coverage,
        "unknown": bool(unknown or coverage.get("verification_partial") or (coverage["searched"] and not observations)),
        "elapsed_ms": round((monotonic() - trace.started) * 1000),
    }


def _rank(rows, contexts, criteria, verdicts):
    unknown = False
    ranked = {}
    for row in rows:
        conditions = verdicts[row["evidence_id"]]
        match_count = sum(item["status"] == "match" for item in conditions)
        unknown |= any(item["status"] == "unknown" for item in conditions)
        if not match_count:
            continue
        clip, recorded = contexts[row["run_id"]]
        offset = row["offset_ms"]
        result = {
            "clip_id": clip["clip_id"], "run_id": row["run_id"], "track_id": row["track_id"],
            "camera": clip["camera"], "clip_label": clip["label"],
            "evidence_id": row["evidence_id"], "offset_ms": offset,
            "recorded_at": (recorded + timedelta(milliseconds=offset)).isoformat() if recorded else None,
            "matched_count": match_count, "condition_count": len(criteria), "conditions": conditions,
            "media_url": f"/media/video/{row['run_id']}",
            "thumbnail_url": f"/media/evidence/{row['run_id']}/{row['evidence_id']}",
        }
        key = (result["clip_id"], result["run_id"], result["track_id"])
        if key not in ranked or _sort_key(result) < _sort_key(ranked[key]):
            ranked[key] = result
    return ranked, unknown
