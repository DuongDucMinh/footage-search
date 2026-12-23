from __future__ import annotations

from datetime import datetime, timedelta
from fractions import Fraction
from time import monotonic

from footage_search.captions import facts_for_row
from footage_search.upper_body import is_shirtless_query, shirtless_verdict
from footage_search.request_scope import read_request
from footage_search.roi import SearchRegion
from footage_search.retrieval import SearchOptions, default_embedder, retrieve, verify, color_verdict, drinkware_verdict, content_words, _rule
from footage_search.color_intent import color_variants
from footage_search.tracing import Trace
from footage_search.visuals import track_frame_qualities
from footage_search.garment_review import color_garment_criterion, possible_black_top, verify_candidates
import re


def parse_date(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Giờ ghi cần kèm múi giờ hoặc độ lệch UTC.")
    return parsed


class UnsupportedQuery(ValueError):
    pass


def _intersect_scope(clips, area, camera, clip_id, start, end, spoken):
    source_ids, spoken_start, spoken_end = spoken
    matching = [row for row in clips
                if (source_ids is None or row["clip_id"] in source_ids)
                and (not area or row["area"] == area)
                and (not camera or row["camera"] == camera)
                and (not clip_id or row["clip_id"] == clip_id)]
    if not matching and (source_ids is not None or clip_id or (area and camera)):
        raise UnsupportedQuery("Phạm vi trong yêu cầu không giao với bộ lọc đang chọn.")
    start = max(filter(None, (start, spoken_start)), default=None)
    end = min(filter(None, (end, spoken_end)), default=None)
    if start and end and start > end:
        raise UnsupportedQuery("Khoảng giờ trong yêu cầu và bộ lọc không giao nhau.")
    return (matching if source_ids is not None else None), start, end


def _sort_key(result):
    return (
        -Fraction(result["matched_count"], result["condition_count"]),
        sum(item["status"] == "mismatch" for item in result["conditions"]),
        -result.get("_evidence_quality", 1.0),
        result["camera"], result["clip_id"], result["offset_ms"], result["evidence_id"],
    )


def _scope(store, area, camera, clip_id, start, end, sources=None, roi=None):
    clips = [
        clip for clip in (store.clips() if sources is None else sources)
        if (not area or clip["area"] == area)
        and (not camera or clip["camera"] == camera)
        and (not clip_id or clip["clip_id"] == clip_id)
    ]
    coverage = {
        "selected": len(clips), "searched": 0, "cameras": 0, "pending": 0,
        "failed": 0, "missing_time": 0, "outside_time": 0, "partial": 0,
    }
    if roi is not None:
        # Recheck after query parsing in case the worker has published a new run.
        roi.check_clip(clips)
        coverage["roi"] = {"total": 0, "inside": 0, "outside": 0, "unknown": 0}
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
        searched_cameras.add((clip["area"], clip["camera"]))
        contexts[clip["published_run"]] = (clip, recorded)
        run_dir = store.root / "runs" / clip["published_run"]
        frame_qualities = track_frame_qualities(run_dir)
        for row in store.observations(clip["published_run"]):
            mark = recorded + timedelta(milliseconds=row["offset_ms"]) if recorded else None
            if (start and mark < start) or (end and mark > end):
                continue
            quality = frame_qualities.get((row["track_id"], row["offset_ms"]))
            if roi is not None:
                counts = coverage["roi"]
                counts["total"] += 1
                point = quality.get("point") if quality else None
                if point is None:
                    counts["unknown"] += 1
                    continue
                if not roi.contains(point):
                    counts["outside"] += 1
                    continue
                counts["inside"] += 1
                row["roi_point"] = point
                row["crop_overlap"] = quality["overlap_ratio"]
            if "overlap_detected" in row:
                # Live candidates carry an explicit check over every detector
                # box at capture time. Migrated legacy rows default to true.
                row["evidence_overlap_ambiguous"] = False
                row["evidence_quality"] = 1.0
            elif quality:
                row["evidence_overlap_ambiguous"] = quality["overlap_ambiguous"]
                row["evidence_quality"] = quality["quality"]
            else:
                # Without same-frame detections, old evidence cannot establish
                # whether the crop also contained another person's pixels.
                row["evidence_overlap_ambiguous"] = False
                row["evidence_quality"] = 1.0
            observations.append(row)

    coverage["cameras"] = len(searched_cameras)
    return coverage, contexts, observations


def search(store, engine, query, area, camera=None, clip_id=None, start=None, end=None, *,
           options=None, embedder=None, criteria=None, interpret_at=None, progress=None,
           roi: SearchRegion | None = None):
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
                options, embedder, criteria, trace, interpret_at, progress, roi,
            )
    except Exception as exc:
        trace.write(getattr(store, "root", None), exc)
        raise
    result["trace_id"] = trace.data["trace_id"]
    result["trace"] = trace.write(getattr(store, "root", None))
    return result


def _search(store, engine, query, area, camera, clip_id, start, end, options, embedder, criteria, trace, interpret_at, progress, roi):
    if progress:
        progress(5, "scope")
    sources = None
    if interpret_at is not None:
        with trace.measure("request_scope"):
            available = store.clips()
            query, *spoken = read_request(query, available, interpret_at)
            sources, start, end = _intersect_scope(
                available, area, camera, clip_id, start, end, spoken,
            )
        if not query:
            raise UnsupportedQuery("Hãy thêm đặc điểm ngoại hình muốn tìm.")
    with trace.measure("scope"):
        coverage, contexts, observations = _scope(store, area, camera, clip_id, start, end, sources, roi)
    trace.data["counts"].update(
        clips_selected=coverage["selected"], clips_searched=coverage["searched"],
        observations_scoped=len(observations),
    )
    if options.debug:
        trace.data["debug"]["scope"] = [row["evidence_id"] for row in observations]
    criteria = criteria if coverage["searched"] else []
    ranked = {}
    unknown = False
    if coverage["searched"] and (roi is None or observations):
        if progress:
            progress(20, "parse")
        with trace.measure("parse_query"):
            if criteria is None:
                criteria = engine.parse(query)
        if not criteria:
            raise UnsupportedQuery("Hãy mô tả đặc điểm nhìn thấy tại một thời điểm.")
        if options.debug:
            trace.data["debug"]["criteria"] = criteria
        if options.method == "exhaustive":
            rows = observations
            reviewed_color = None
            if callable(getattr(store, 'garment_images', None)) and callable(getattr(engine, 'review_garment', None)) and any(
                    re.search(r'\b(?:áo|quần|váy|đồ|trang phục)\b', label, re.I) for label, _ in criteria):
                reviewed_color = color_garment_criterion(criteria)
                rows, review_calls, incomplete = verify_candidates(
                    rows, engine, store.garment_images, limit=options.verify_limit, color_criterion=reviewed_color)
                coverage['verification_partial'] = incomplete
                trace.data['counts']['garment_image_calls'] = review_calls
            if progress:
                progress(55, "verify")
            with trace.measure("verify"):
                eligible = [row for row in rows if not row.get("evidence_overlap_ambiguous")]
                # Explicit bare/covered upper-body evidence is deterministic;
                # omitted clothing stays unknown even in exhaustive mode.
                # A single colour claim already checked on the image is decided
                # by the same fact rule below. No second text review is needed.
                model_criteria = [] if reviewed_color else [(label, english) for label, english in criteria
                                  if not is_shirtless_query(label, english) and color_variants(label, english) is None
                                  and not (content_words(english) & {"cup", "mug"})]
                evaluated = engine.evaluate(model_criteria, eligible) if eligible and model_criteria else {}
                verdicts = {}
                for row in eligible:
                    decisions = {item["label"]: item for item in evaluated.get(row["evidence_id"], [])}
                    conditions = []
                    for label, english in criteria:
                        upper_body = shirtless_verdict(label, english, facts_for_row(row))
                        if upper_body is None:
                            upper_body = color_verdict(label, english, facts_for_row(row))
                        if upper_body is None:
                            upper_body = drinkware_verdict(english, facts_for_row(row))
                        if (upper_body is None and row.get("garment_reviews") and
                                content_words(english) & {"shirt","jacket","coat","pants","jeans","shorts","skirt","dress","sweater","hoodie","uppergarment","lowergarment","clothes","clothing","garment"}):
                            status, reason, _ = _rule(english, facts_for_row(row), label)
                            upper_body = (status, reason)
                        if upper_body is None:
                            conditions.append(decisions[label])
                        else:
                            conditions.append({"label": label, "status": upper_body[0], "reason": upper_body[1]})
                    verdicts[row["evidence_id"]] = conditions
                for row in rows:
                    if row.get("evidence_overlap_ambiguous"):
                        verdicts[row["evidence_id"]] = [
                            {"label": label, "status": "unknown", "reason": None}
                            for label, _ in criteria]
            trace.data["counts"]["qwen_selected"] = len(eligible) if model_criteria else 0
            if options.debug:
                ids = [row["evidence_id"] for row in eligible]
                trace.data["debug"].update(shortlist=ids, qwen=ids)
        else:
            if progress:
                progress(40, "retrieve")
            if embedder is None and options.method in ("dense", "hybrid"):
                embedder = default_embedder()
            rows = retrieve(store, observations, criteria, options, embedder, trace)
            if callable(getattr(store, 'garment_images', None)) and callable(getattr(engine, 'review_garment', None)) and any(
                    re.search(r'\b(?:áo|quần|váy|đồ|trang phục)\b', label, re.I) for label, _ in criteria):
                rows, review_calls, incomplete = verify_candidates(
                    rows, engine, store.garment_images, limit=options.verify_limit,
                    color_criterion=color_garment_criterion(criteria))
                coverage['verification_partial'] = incomplete
                trace.data['counts']['garment_image_calls'] = review_calls
            with trace.measure("verify"):
                if progress:
                    progress(55, "verify")
                verdicts, over_budget = verify(engine, rows, criteria, options, trace, progress=progress)
            coverage["verification_partial"] = coverage.get("verification_partial",False) or len(rows) < len(observations) or over_budget
        if roi is not None:
            black_labels = {label for label, english in criteria
                            if color_garment_criterion([(label, english)])
                            and "black" in content_words(english)
                            and content_words(english) & {"shirt", "uppergarment"}}
            if black_labels:
                directory = store.root / "runs" / roi.run_id
                for row in rows:
                    for condition in verdicts[row["evidence_id"]]:
                        if (condition["label"] in black_labels and condition["status"] == "unknown"
                                and possible_black_top(directory, row)):
                            condition.update(possible=True, reason="Áo sẫm màu, vùng thân trên nhìn gần đen. Cần xem ảnh để xác nhận.")
        trace.data["counts"].update(conditions=len(criteria), shortlist=len(rows))
        if options.debug:
            trace.data["debug"]["verdicts"] = verdicts
        if progress:
            progress(95, "rank")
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
                    if any(value["status"] == "match" or value.get("possible") for value in verdicts[evidence_id])
                    else "verification_budget" if evidence_id in debug.get("over_budget", [])
                    else "no_confirmed_match"
                )
    trace.data["counts"]["result_tracks"] = len(ranked)
    scope = {"area": area, "camera": camera, "clip_id": clip_id,
             "start": start.isoformat() if start else None, "end": end.isoformat() if end else None}
    if roi is not None:
        scope["roi"] = roi.model_dump()
        # Known points all outside the region is a valid empty result. Missing
        # locations or no evidence in the selected time window are inconclusive.
        unknown |= bool(coverage["roi"]["unknown"] or not coverage["roi"]["total"])
    elif coverage["searched"] and not observations:
        unknown = True
    if sources is not None:
        areas = {row["area"] for row in sources}
        cameras = {(row["area"], row["camera"]) for row in sources}
        scope.update(area=next(iter(areas)) if len(areas) == 1 else None,
                     camera=next(iter(cameras))[1] if len(cameras) == 1 else None,
                     sources=[{"area": row["area"], "camera": row["camera"], "clip_id": row["clip_id"]}
                              for row in sources])
    ordered_results = sorted(ranked.values(), key=_sort_key)
    for item in ordered_results:
        item.pop("_evidence_quality", None)
    return {
        "criteria": [label for label, _ in criteria or []],
        "scope": scope,
        "results": ordered_results,
        "coverage": coverage,
        "unknown": bool(unknown or coverage.get("verification_partial")),
        "elapsed_ms": round((monotonic() - trace.started) * 1000),
    }


def _rank(rows, contexts, criteria, verdicts):
    unknown = False
    ranked = {}
    for row in rows:
        conditions = verdicts[row["evidence_id"]]
        if row.get("evidence_overlap_ambiguous"):
            conditions = [dict(item, status="unknown", reason=None) for item in conditions]
        match_count = sum(item["status"] == "match" for item in conditions)
        unknown |= any(item["status"] == "unknown" for item in conditions)
        if not match_count and not any(item.get("possible") for item in conditions):
            continue
        clip, recorded = contexts[row["run_id"]]
        offset = row["offset_ms"]
        result = {
            "clip_id": clip["clip_id"], "run_id": row["run_id"], "track_id": row["track_id"],
            "area": clip["area"], "camera": clip["camera"], "clip_label": clip["label"],
            "evidence_id": row["evidence_id"], "offset_ms": offset,
            "recorded_at": (recorded + timedelta(milliseconds=offset)).isoformat() if recorded else None,
            "matched_count": match_count, "condition_count": len(criteria), "conditions": conditions,
            "_evidence_quality": row.get("evidence_quality", 1.0),
            "media_url": f"/media/video/{row['run_id']}",
            "thumbnail_url": f"/media/evidence/{row['run_id']}/{row['evidence_id']}",
        }
        if "roi_point" in row:
            result["roi_point"] = row["roi_point"]
        key = (result["clip_id"], result["run_id"], result["track_id"])
        if key not in ranked or _sort_key(result) < _sort_key(ranked[key]):
            ranked[key] = result
    return ranked, unknown
