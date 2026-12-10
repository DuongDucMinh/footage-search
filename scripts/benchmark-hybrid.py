#!/usr/bin/env python3
"""Compare footage-search variants on a stable copy of one library."""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import math
import os
import platform
import random
import re
import sqlite3
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def read_manifest(path):
    return json.loads(path.read_text(encoding="utf-8"))


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def write_json(path, value):
    path.write_text(encode(value) + "\n", encoding="utf-8")


def fingerprint(paths):
    hashes = {}
    for path in sorted(paths):
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashlib.sha256(encode(hashes).encode()).hexdigest()


def make_snapshot(source, destination):
    source_db = source.resolve() / "library.sqlite3"
    if not source_db.is_file():
        raise ValueError(f"Library database missing: {source_db}")
    uri = source_db.as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as original, sqlite3.connect(destination / "library.sqlite3") as copy:
        original.backup(copy)
    return hashlib.sha256((destination / "library.sqlite3").read_bytes()).hexdigest()


def matrix():
    yield {"method": "exhaustive"}
    for method in ("bm25", "dense", "hybrid"):
        for representation in ("whole", "chunk"):
            languages = ("vi", "en") if method != "bm25" else (None,)
            for language in languages:
                variant = {"method": method, "representation": representation}
                if language:
                    variant["dense_language"] = language
                yield variant


def variant_name(variant):
    return "/".join(variant[key] for key in ("method", "representation", "dense_language") if key in variant)


def ratio(num, den):
    return num / den if den else None


def rank_metrics(row, case, top_k):
    expected = set(case.get("expected_evidence_ids", []))
    pool_positive = set(case.get("pool_positive_evidence_ids", []))
    forbidden = set(case.get("forbidden_full_match_ids", []))
    judged = set(case.get("judged_evidence_ids", []))
    if judged:
        judged.update(expected)
    top = [card["evidence_id"] for card in row["results"][:top_k]]
    full = {card["evidence_id"] for card in row["results"]
            if card["condition_count"] > 0 and card["matched_count"] == card["condition_count"]}
    full_hits = expected & full & set(top)
    full_top = full & set(top)
    # Only explicit positive and negative judgments resolve a full-match claim.
    # Unknown and unjudged evidence must not enter the denominator.
    resolved_full = full_top & (expected | pool_positive | forbidden)
    debug = row.get("trace", {}).get("debug", {})
    shortlist = debug.get("shortlist")
    if shortlist is None and row["variant"] == "exhaustive":
        shortlist = row["scope_evidence_ids"]
    if shortlist is not None:
        shortlist = set(shortlist)
    verified_full = {key for key, statuses in debug.get("verdicts", {}).items()
                     if statuses and all(status == "match" for status in statuses)}
    first_hit = next((rank for rank, item in enumerate(top, 1) if item in expected), None)
    return {
        "expected_count": len(expected),
        "recall_at_k": ratio(len(expected & set(top)), len(expected)),
        "full_recall_at_k": ratio(len(full_hits), len(expected)),
        "case_full_hit_at_k": int(bool(full_hits)) if expected else None,
        "mrr_at_k": (1 / first_hit if first_hit else 0) if expected else None,
        "judged_precision_at_k": ratio(len(expected & set(top)), len(judged & set(top))) if judged else None,
        "judged_results_at_k": len(judged & set(top)),
        "full_match_precision_at_k": ratio(len(full_top & (expected | pool_positive)), len(resolved_full)),
        "full_match_judged_at_k": len(resolved_full),
        "full_match_correct_at_k": len(full_top & (expected | pool_positive)),
        "full_match_unresolved_at_k": len(full_top - resolved_full),
        "shortlist_recall": ratio(len(expected & shortlist), len(expected)) if shortlist is not None else None,
        "expected_missed_shortlist": sorted(expected - shortlist) if shortlist is not None else None,
        "expected_missed_branches": {
            branch: sorted(expected - {item for ranking in rankings for item in ranking})
            for branch, rankings in debug.get("branches", {}).items()
        },
        "expected_missed_verification": sorted((expected & shortlist) - verified_full) if shortlist is not None else None,
        "expected_missed_cards": sorted(expected - set(top)),
        "expected_missed_full_cards": sorted(expected - full_hits),
        "forbidden_full_matches": sorted(forbidden & full),
        "forbidden_full_verdicts": sorted(forbidden & verified_full),
        "negative_case_passed": not (forbidden & full) if forbidden else None,
    }


def search_parameters(case):
    from footage_search.search import parse_date

    return {**{key: case.get(key) for key in ("camera", "clip_id")},
            **{key: parse_date(case.get(key)) for key in ("start", "end")}}


def load_scope(store, case):
    from datetime import timedelta
    from footage_search.search import parse_date

    params = search_parameters(case)
    in_scope = []
    for clip in store.clips():
        if clip["area"] != case["area"] or not clip["published_run"]:
            continue
        if any(params[key] and clip[key] != params[key] for key in ("camera", "clip_id")):
            continue
        recorded = parse_date(clip["recorded_at"])
        if not recorded and (params["start"] or params["end"]):
            continue
        for row in store.observations(clip["published_run"]):
            timestamp = recorded + timedelta(milliseconds=row["offset_ms"]) if recorded else None
            if params["start"] and timestamp < params["start"]:
                continue
            if params["end"] and timestamp > params["end"]:
                continue
            in_scope.append(row["evidence_id"])
    return in_scope


def retrieval_rows(args, manifest):
    from footage_search.models import Ollama
    from footage_search.retrieval import SearchOptions
    from footage_search.search import search
    from footage_search.storage import Store

    cases = manifest.get("cases", [])
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Manifest needs at least one case with a unique id.")
    variants = [item for item in matrix() if not args.variant or variant_name(item) in args.variant]
    if args.variant and set(args.variant) != set(map(variant_name, variants)):
        raise ValueError("Unknown matrix variant. Check retrieval --help.")
    with TemporaryDirectory(prefix="footage-benchmark-") as path:
        snapshot = Path(path)
        if args.fixture:
            sys.path.insert(0, str(ROOT / "tests"))
            from hybrid_fixture import FixtureEmbedder, FixtureEngine, seed

            store = Store(snapshot)
            seed(store, style="lines")
            engine = FixtureEngine()
            embedder = FixtureEmbedder()
            snapshot_fingerprint = hashlib.sha256(encode(manifest).encode()).hexdigest()
        else:
            snapshot_fingerprint = make_snapshot(args.library, snapshot)
            store = Store(snapshot)
            engine = Ollama()
            embedder = None
        scopes = {case["id"]: load_scope(store, case) for case in cases}
        for case in cases:
            missing = set(case.get("expected_evidence_ids", [])) - set(scopes[case["id"]])
            if missing:
                raise ValueError(f"Case {case['id']} references missing or out-of-scope evidence: {sorted(missing)}")
            if args.controlled and "criteria" not in case and not (args.fixture and "criteria_en" in case):
                raise ValueError(f"Case {case['id']} needs paired criteria for controlled execution.")
        repeat_rng = random.Random(args.seed)
        for iteration in range(1, args.repeat + 1):
            work = [(case, variant) for case in cases for variant in variants]
            repeat_rng.shuffle(work)
            for case, variant in work:
                row = {"case_id": case["id"], "variant": variant_name(variant), "repeat": iteration,
                       "cache_pass": "first_pass" if iteration == 1 else "repeat_pass",
                       "scope_count": len(scopes[case["id"]]), "top_k": args.top_k,
                       "snapshot_sha256": snapshot_fingerprint}
                if args.debug_inputs:
                    row["query"] = case["query"]
                criteria = case.get("criteria") if args.controlled else None
                if args.controlled and args.fixture and criteria is None:
                    criteria = list(zip(map(str.strip, case["query"].split(",")), case["criteria_en"], strict=True))
                parse_before = len(engine.queries) if args.fixture else 0
                evaluate_before = len(engine.batches) if args.fixture else 0
                start = perf_counter()
                try:
                    returned = search(
                        store, engine, case["query"], case["area"], **search_parameters(case),
                        options=SearchOptions(**variant, shortlist_limit=args.shortlist,
                                              verify_limit=args.verify_limit, debug=True),
                        embedder=embedder, criteria=criteria,
                    )
                    trace = returned.get("trace") or {}
                    if args.debug_inputs:
                        row["parsed_criteria"] = trace.get("debug", {}).get("criteria")
                        row["verdict_details"] = trace.get("debug", {}).get("verdicts")
                    if args.fixture:
                        trace["model"] = {"calls": len(engine.queries) - parse_before
                                                   + len(engine.batches) - evaluate_before}
                    row.update(
                        elapsed_ms=round((perf_counter() - start) * 1000, 3),
                        trace=scrub_trace(trace),
                        coverage=returned.get("coverage"),
                        results=[{
                            "evidence_id": card["evidence_id"], "track_id": card["track_id"],
                            "offset_ms": card["offset_ms"], "matched_count": card["matched_count"],
                            "condition_count": card["condition_count"],
                            "statuses": [condition["status"] for condition in card["conditions"]],
                        } for card in returned["results"]],
                    )
                    row["scope_evidence_ids"] = scopes[case["id"]]
                    row.update(rank_metrics(row, case, args.top_k))
                    del row["scope_evidence_ids"]
                except Exception as error:
                    row.update(error=type(error).__name__, elapsed_ms=round((perf_counter() - start) * 1000, 3))
                    trace_path = snapshot / "traces.jsonl"
                    if trace_path.exists():
                        last_trace = json.loads(trace_path.read_text(encoding="utf-8").splitlines()[-1])
                        if last_trace.get("status") == "error":
                            row["trace"] = scrub_trace(last_trace)
                    if args.debug_inputs:
                        row["error_detail"] = str(error)
                yield row


def scrub_trace(trace):
    """Keep diagnostic IDs and counts while stripping caption/query/model-output text."""
    output = {key: trace[key] for key in ("trace_id", "stages_ms", "counts", "model", "cache", "error_type", "status")
              if key in trace}
    if "debug" in trace:
        debug = trace["debug"]
        output["debug"] = {key: debug[key] for key in ("scope", "shortlist", "qwen", "retrieved",
                                                       "drop_reasons", "over_budget")
                           if key in debug}
        output["debug"]["branches"] = {
            branch: list(conditions.values()) if isinstance(conditions, dict) else conditions
            for branch, conditions in debug.get("branches", {}).items()
        }
        if isinstance(debug.get("verdicts"), dict):
            output["debug"]["verdicts"] = {
                evidence_id: [item.get("status") for item in items]
                for evidence_id, items in debug["verdicts"].items() if isinstance(items, list)
            }
    return output


def contains_group(caption, group):
    lower = re.sub(r"[^\w]+", " ", caption.casefold())
    return any(re.search(r"(?<!\w)" + re.escape(re.sub(r"[^\w]+", " ", term.casefold())) + r"(?!\w)", lower)
               for term in group)


def caption_rows(args, manifest):
    from footage_search.captions import STYLES, parse_caption
    from footage_search.models import Ollama
    from footage_search.tracing import Trace

    crops = manifest.get("crops", [])
    if not crops or len({crop["id"] for crop in crops}) != len(crops):
        raise ValueError("Manifest needs at least one crop with a unique id.")
    engine = Ollama()
    rng = random.Random(args.seed)
    for iteration in range(1, args.repeat + 1):
        work = [(crop, style) for crop in crops for style in (args.style or STYLES)]
        rng.shuffle(work)
        yield from caption_pass(args, engine, work, iteration, Trace, parse_caption)


def caption_pass(args, engine, work, iteration, trace_class, parse_caption):
    for crop, style in work:
        path = (args.manifest.parent / crop["path"]).resolve()
        image = path.read_bytes()
        row = {"case_id": crop["id"], "variant": style, "crop_sha256": hashlib.sha256(image).hexdigest(),
               "repeat": iteration, "cache_pass": "first_pass" if iteration == 1 else "repeat_pass"}
        trace = trace_class("caption_comparison", style=style)
        expected = crop.get("required_aliases", [])
        forbidden = crop.get("forbidden_aliases", [])
        start = perf_counter()
        try:
            with trace.activate():
                with trace.measure("generate_caption"):
                    raw = engine.caption_variant(base64.b64encode(image).decode(), style)
                if args.debug_inputs:
                    row["caption"] = raw
                row["raw_forbidden_mentions"] = sum(contains_group(raw, group) for group in forbidden) if forbidden else None
                with trace.measure("parse_caption"):
                    facts = parse_caption(raw, style)
            descriptions = "\n".join(fact["description"] for fact in facts)
            row.update(
                elapsed_ms=round((perf_counter() - start) * 1000, 3),
                fact_count=len(facts), parse_pass=True,
                expected_count=len(expected),
                visible_coverage=ratio(sum(contains_group(descriptions, group) for group in expected), len(expected)),
                forbidden_mentions=sum(contains_group(descriptions, group) for group in forbidden) if forbidden else None,
            )
            if args.debug_inputs:
                row["facts"] = facts
        except Exception as error:
            row.update(error=type(error).__name__, elapsed_ms=round((perf_counter() - start) * 1000, 3))
            row["trace"] = scrub_trace(trace.write(None, error))
            if args.debug_inputs:
                row["error_detail"] = str(error)
        else:
            row["trace"] = scrub_trace(trace.write(None))
        yield row


def percentile(values, proportion):
    return sorted(values)[max(0, math.ceil(proportion * len(values)) - 1)] if values else None


def mean(values):
    values = [value for value in values if value is not None]
    return round(statistics.mean(values), 6) if values else None


def model_value(row, key):
    return row.get("trace", {}).get("model", {}).get(key)


def summarize(args, rows):
    output = []
    for variant in dict.fromkeys(row["variant"] for row in sorted(rows, key=lambda item: item["variant"])):
        group = [row for row in rows if row["variant"] == variant]
        measured = [row for row in group if not row.get("error")]
        latencies = [row["elapsed_ms"] for row in measured]
        repeat_latencies = [row["elapsed_ms"] for row in measured if row["cache_pass"] == "repeat_pass"]
        model_ms = [model_value(row, "total_duration_ms") for row in group]
        stages = {stage for row in measured for stage in row.get("trace", {}).get("stages_ms", {})}
        billed_proxy = (round(args.rate_per_hour * sum(model_ms) / 3_600_000, 8)
                        if args.rate_per_hour is not None and model_ms and all(ms is not None for ms in model_ms)
                        else None)
        stats = {
            "variant": variant, "runs": len(group), "errors": len(group) - len(measured),
            "p50_ms": round(statistics.median(latencies), 3) if latencies else None,
            "p95_ms": percentile(latencies, 0.95),
            "repeat_p95_ms": percentile(repeat_latencies, 0.95),
            "model_calls_avg": mean(model_value(row, "calls") for row in group),
            "prompt_tokens_avg": mean(model_value(row, "prompt_tokens") for row in group),
            "output_tokens_avg": mean(model_value(row, "output_tokens") for row in group),
            "model_duration_ms_avg": mean(model_ms),
            "model_load_ms_avg": mean(model_value(row, "load_duration_ms") for row in group),
            "active_model_cost_proxy": billed_proxy,
            "stage_p50_ms": {
                stage: percentile([row["trace"]["stages_ms"][stage] for row in measured
                                   if stage in row.get("trace", {}).get("stages_ms", {})], 0.50)
                for stage in sorted(stages)
            },
        }
        if args.command == "retrieval":
            stats.update(
                recall_at_k=mean(row.get("recall_at_k") for row in measured),
                full_recall_at_k=mean(row.get("full_recall_at_k") for row in measured),
                case_full_hit_at_k=mean(row.get("case_full_hit_at_k") for row in measured),
                recall_samples=sum(row.get("recall_at_k") is not None for row in measured),
                mrr_at_k=mean(row.get("mrr_at_k") for row in measured),
                shortlist_recall=mean(row.get("shortlist_recall") for row in measured),
                judged_precision_at_k=mean(row.get("judged_precision_at_k") for row in measured),
                judged_results_at_k=sum(row.get("judged_results_at_k", 0) for row in measured),
                full_match_precision_at_k=ratio(
                    sum(row.get("full_match_correct_at_k", 0) for row in measured),
                    sum(row.get("full_match_judged_at_k", 0) for row in measured)),
                full_match_judged_at_k=sum(row.get("full_match_judged_at_k", 0) for row in measured),
                full_match_unresolved_at_k=sum(row.get("full_match_unresolved_at_k", 0) for row in measured),
                forbidden_full_matches=sum(len(row.get("forbidden_full_matches", [])) for row in measured),
                forbidden_full_verdicts=sum(len(row.get("forbidden_full_verdicts", [])) for row in measured),
                negative_cases=sum(row.get("negative_case_passed") is not None for row in measured),
            )
        else:
            stats.update(parse_rate=ratio(sum(row["parse_pass"] for row in measured), len(group)),
                         visible_coverage=mean(row["visible_coverage"] for row in measured),
                         forbidden_mentions=sum(row["forbidden_mentions"] or 0 for row in measured),
                         raw_forbidden_mentions=sum(row.get("raw_forbidden_mentions") or 0 for row in group),
                         forbidden_samples=sum(row["forbidden_mentions"] is not None for row in measured))
        output.append(stats)
    return output


def compare(args, stats):
    if args.command != "retrieval":
        return {}
    completed = [row for row in stats if not row["errors"] and row["p95_ms"] is not None]
    quality = [row for row in completed if row["case_full_hit_at_k"] is not None]
    comparable = [
        row for row in quality if row["negative_cases"] > 0 and
        not row["forbidden_full_matches"] and not row["forbidden_full_verdicts"]
    ]
    baseline = next((row["case_full_hit_at_k"] for row in comparable if row["variant"] == "exhaustive"), None)
    candidates = [row for row in comparable if baseline is not None and row["case_full_hit_at_k"] >= baseline]

    def cost(row):
        work = row["active_model_cost_proxy"]
        if work is None:
            work = row["model_calls_avg"]
        return work if work is not None else math.inf

    def performance(row):
        return (-row["case_full_hit_at_k"], row["p95_ms"], cost(row))

    def dominates(a, b):
        a_values, b_values = performance(a), performance(b)
        return all(x <= y for x, y in zip(a_values, b_values)) and a_values != b_values

    frontier = sorted((row for row in candidates if not any(dominates(other, row) for other in candidates)),
                      key=performance)
    cheapest = min(completed, key=lambda row: (cost(row), row["p95_ms"]), default=None)
    fastest = min(completed, key=lambda row: row["p95_ms"], default=None)
    return {
        "status": (
            "Ngưỡng chất lượng yêu cầu giữ tỷ lệ ca khớp đủ của baseline và qua các ca đối chứng."
            if baseline is not None else "Chưa có baseline đủ điều kiện để chọn mặc định."
        ),
        "baseline_case_full_hit_at_k": baseline,
        "eligible": [row["variant"] for row in candidates],
        "pareto": [row["variant"] for row in frontier],
        "highest_recall": min(quality, key=performance)["variant"] if quality else "Chưa xác định",
        "lowest_p95": fastest["variant"] if fastest else "Chưa xác định",
        "lowest_active_cost_or_model_calls": cheapest["variant"] if cheapest and math.isfinite(cost(cheapest))
        else "Chưa xác định",
    }


def source_fingerprint(args):
    code = list((ROOT / "footage_search").glob("*.py")) + [Path(__file__).resolve(), ROOT / "pyproject.toml"]
    if args.fixture:
        code.append(ROOT / "tests" / "hybrid_fixture.py")
    return fingerprint(code)


def provenance(args, manifest_path, rows, source_sha256):
    try:
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except subprocess.SubprocessError:
        revision = None
    return {
        "created_at_utc": utc_now(), "command": args.command, "mode": "fixture" if args.fixture else "real",
        "manifest_name": manifest_path.name, "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "source_tree_sha256": source_sha256, "source_unchanged_during_run": source_sha256 == source_fingerprint(args),
        "git_head": revision,
        "environment": {"platform": platform.platform(), "python": sys.version.split()[0],
                        "sqlite": sqlite3.sqlite_version,
                        "ollama_route": "explicit" if os.getenv("FOOTAGE_OLLAMA_URL") else "default"},
        "model": os.getenv("FOOTAGE_MODEL", "qwen3-vl:2b-instruct") if not args.fixture else "fixture",
        "text_model": os.getenv("FOOTAGE_TEXT_MODEL", os.getenv("FOOTAGE_MODEL", "qwen3-vl:2b-instruct"))
        if not args.fixture else "fixture",
        "embedding_model": os.getenv("FOOTAGE_EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
        if args.command == "retrieval" and not args.fixture else None,
        "embedding_revision": os.getenv("FOOTAGE_EMBEDDING_REVISION"),
        "rate_per_hour": args.rate_per_hour, "currency": args.currency,
        "options": {key: getattr(args, key) for key in
                    ("seed", "debug_inputs", "top_k", "shortlist", "verify_limit", "repeat", "controlled", "style")
                    if hasattr(args, key)},
        "snapshot_sha256": next((row["snapshot_sha256"] for row in rows if "snapshot_sha256" in row), None),
    }


def report_columns(command, currency):
    common = [
        ("variant", "Cấu hình"), ("runs", "Lượt"), ("errors", "Lỗi"),
        ("p50_ms", "p50 (ms)"), ("p95_ms", "p95 (ms)"),
        ("repeat_p95_ms", "p95 lần lặp (ms)"),
    ]
    quality = ([
        ("recall_at_k", "Recall thẻ@K"), ("full_recall_at_k", "Recall khớp đủ@K"),
        ("case_full_hit_at_k", "Tỷ lệ ca có khớp đủ@K"),
        ("shortlist_recall", "Recall shortlist"),
        ("forbidden_full_matches", "Khớp đầy đủ sai"),
    ] if command == "retrieval" else [
        ("parse_rate", "Tỷ lệ phân tích đầu ra"), ("visible_coverage", "Bao phủ từ khóa chuẩn"),
        ("raw_forbidden_mentions", "Đề cập kiểm tra ngoài mục tiêu"),
        ("forbidden_mentions", "Đặc điểm ngoài mục tiêu sau tách"),
    ])
    return common + quality + [
        ("model_calls_avg", "Lượt gọi model TB"),
        ("model_duration_ms_avg", "Thời gian model TB (ms)"),
        ("active_model_cost_proxy", f"Chi phí model ước tính ({currency})"),
    ]


def display(value):
    return "—" if value is None else (f"{value:.8f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value))


def limitations(metadata):
    items = [
        "Recall chỉ áp dụng cho các mốc đã đối chiếu trong manifest. Recall thẻ tính cả khớp một phần. Tỷ lệ ca có khớp đủ tính mỗi truy vấn một lần, kể cả khi có nhiều ảnh tham chiếu của cùng track.",
        "Độ trễ p50/p95 tính trên lượt chạy thành công, với p95 dùng phương pháp nearest-rank.",
        "Chi phí ước tính bằng thời gian xử lý được Ollama báo cáo nhân với đơn giá VM giả định. Hóa đơn phụ thuộc thời gian bật VM, ổ đĩa và mạng.",
        "Lượt đầu và lượt lặp không kiểm soát việc Ollama dỡ model, nên không đại diện chính xác cho cold/warm.",
    ]
    if metadata["mode"] == "fixture":
        items.insert(0, "Fixture dùng engine và embedding giả lập. Latency và số lượt gọi chỉ kiểm chứng công cụ.")
    if metadata["command"] == "caption":
        items[0 if metadata["mode"] != "fixture" else 1] = (
            "Bao phủ từ khóa chỉ kiểm tra các nhóm từ đồng nghĩa đã ghi, nên cần đối chiếu ảnh để kết luận chất lượng caption."
        )
    if metadata.get("source_unchanged_during_run") is False:
        items.append("Mã trong workspace thay đổi trong khoảng chạy. Dùng một bản mã cố định khi cần đối chiếu lại số đo.")
    return items


def write_markdown(path, payload):
    meta, stats, decision = (payload[key] for key in ("metadata", "variants", "selection"))
    cols = report_columns(meta["command"], meta["currency"])
    lines = ["# Kết quả benchmark footage-search", "",
             f"- Chế độ {meta['mode']}, phép thử {meta['command']}, thời điểm UTC {meta['created_at_utc']}.",
             f"- Tập truy vấn hoặc crop `{meta['manifest_name']}`, SHA-256 `{meta['manifest_sha256']}`.",
             f"- Phiên bản mã SHA-256 `{meta['source_tree_sha256']}`.",
             "", "| " + " | ".join(label for _, label in cols) + " |",
             "| " + " | ".join("---" for _ in cols) + " |"]
    lines.extend("| " + " | ".join(display(row.get(key)) for key, _ in cols) + " |" for row in stats)
    if decision:
        lines.extend(["", "## Kết quả theo từng tiêu chí", "", decision["status"], "",
                      f"- Qua ngưỡng chất lượng **{', '.join(decision.get('eligible', [])) or 'chưa xác định'}**.",
                      f"- Pareto trong nhóm qua ngưỡng **{', '.join(decision.get('pareto', [])) or 'chưa xác định'}**.",
                      "- Các vị trí dẫn đầu dưới đây xét tất cả cấu hình hoàn thành.",
                      f"- Tỷ lệ ca có khớp đủ cao nhất **{decision.get('highest_recall', 'chưa xác định')}**.",
                      f"- p95 thấp nhất **{decision.get('lowest_p95', 'chưa xác định')}**.",
                      f"- Chi phí hoặc lượt model ít nhất **{decision.get('lowest_active_cost_or_model_calls', 'chưa xác định')}**."])
    lines += ["", "## Cách đọc số liệu", ""] + [f"- {item}" for item in limitations(meta)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_dashboard(path, payload):
    from html import escape

    meta, stats, decision = (payload[key] for key in ("metadata", "variants", "selection"))
    cols = report_columns(meta["command"], meta["currency"])
    header = "".join(f'<th scope="col">{escape(label)}</th>' for _, label in cols)
    frontier = set(decision.get("pareto", []))
    fastest = decision.get("lowest_p95", "Chưa xác định")
    cheapest = decision.get("lowest_active_cost_or_model_calls", "Chưa xác định")
    accurate = decision.get("highest_recall", "Chưa xác định")
    rows = []
    ceiling = max((row["p95_ms"] or 0 for row in stats), default=0) or 1
    for row in stats:
        values = []
        for key, _ in cols:
            shown = escape(display(row.get(key)))
            if key == "variant":
                shown = f'<strong>{shown}</strong>'
                if row["variant"] in frontier:
                    shown += '<span class="mark">Pareto qua ngưỡng</span>'
            if key == "p95_ms" and row[key] is not None:
                shown += f'<meter min="0" max="{ceiling:.3f}" value="{row[key]:.3f}"></meter>'
            values.append(f"<td>{shown}</td>")
        rows.append("<tr>" + "".join(values) + "</tr>")
    notes = "".join(f"<li>{escape(item)}</li>" for item in limitations(meta))
    cards = "".join(
        f"<div class='card'><span>{escape(label)}</span><strong>{escape(value)}</strong></div>"
        for label, value in (("Tỷ lệ ca có khớp đủ cao nhất", accurate), ("p95 thấp nhất", fastest), ("Ít chi phí hoặc lượt model nhất", cheapest))
    ) if decision else ""
    gate_note = (
        f"<p>{escape(decision['status'])} Nhóm qua ngưỡng: "
        f"{escape(', '.join(decision['eligible']) or 'chưa xác định')}. "
        "Các vị trí dẫn đầu xét tất cả cấu hình hoàn thành.</p>"
    ) if decision else ""
    stages = sorted({stage for row in stats for stage in row["stage_p50_ms"]})
    stage_header = "".join(f'<th scope="col">{escape(stage)}</th>' for stage in stages)
    stage_rows = "".join(
        "<tr><th scope='row'>" + escape(row["variant"]) + "</th>" +
        "".join(f'<td>{escape(display(row["stage_p50_ms"].get(stage)))}</td>' for stage in stages) +
        "</tr>" for row in stats
    )
    stage_table = (
        '<details><summary>Thời gian p50 theo bước (ms)</summary><div class="table"><table>'
        f'<thead><tr><th scope="col">Cấu hình</th>{stage_header}</tr></thead>'
        f'<tbody>{stage_rows}</tbody></table></div></details>'
    ) if stages else ""
    html = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kết quả benchmark footage-search</title>
<style>
:root{{color-scheme:light;--text:#18252b;--muted:#42545b;--line:#d6e0e1;--accent:#115f64}}
*{{box-sizing:border-box}}body{{margin:0;background:#f1f5f4;color:var(--text);font:15px/1.6 system-ui,sans-serif}}
main{{margin:auto;max-width:1280px;padding:clamp(16px,4vw,64px)}}
h1{{font-size:clamp(2rem,5vw,3.1rem);letter-spacing:-.055em;line-height:1.1;margin:12px 0}}
p,li{{color:var(--muted)}}a{{color:var(--accent)}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:24px 0}}
.card{{padding:16px;background:white;border:1px solid var(--line);border-radius:8px}}.card span,.card strong{{display:block}}
.card strong{{font-size:1.15rem;color:var(--accent)}}.table{{overflow:auto;border:1px solid var(--line);border-radius:8px;background:white}}
table{{width:100%;border-collapse:collapse}}th,td{{padding:12px;text-align:right;border-bottom:1px solid var(--line);white-space:nowrap}}
th{{background:#e3eeec}}th:first-child,td:first-child{{text-align:left}}.mark{{margin-left:8px;font-size:.8rem;color:var(--accent)}}
meter{{display:block;width:100%;accent-color:var(--accent)}}.links{{display:flex;gap:18px;flex-wrap:wrap}}
details{{margin-top:18px}} summary{{cursor:pointer;font-weight:650}} details .table{{margin-top:8px}}
</style></head>
<body><main><h1>Kết quả benchmark footage-search</h1>
<p>{escape(meta['mode'])} · {escape(meta['command'])} · {escape(meta['created_at_utc'])}</p>
<div class="links"><a href="summary.csv">Bảng CSV</a><a href="rows.jsonl">Kết quả từng lượt</a><a href="summary.md">Báo cáo Markdown</a></div>
<div class="cards">{cards}</div>
{gate_note}
<div class="table"><table><thead><tr>{header}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
{stage_table}
<h2>Cách đọc số liệu</h2><ul>{notes}</ul>
</main></body></html>"""
    path.write_text(html, encoding="utf-8")


def run(args):
    if args.fixture:
        args.manifest = ROOT / "tests" / "fixtures" / "hybrid-pilot.json"
        if args.rate_per_hour is not None:
            raise ValueError("Do not infer a monetary cost from the fixture.")
    if not args.manifest:
        raise ValueError("Choose --manifest or --fixture.")
    source_sha256 = source_fingerprint(args)
    output = args.output or (ROOT / "data" / "benchmarks" / f"{args.command}-{uuid4().hex[:10]}")
    output.mkdir(parents=True, exist_ok=False)
    manifest = read_manifest(args.manifest)
    rows = []
    generator = retrieval_rows(args, manifest) if args.command == "retrieval" else caption_rows(args, manifest)
    with (output / "rows.jsonl").open("w", encoding="utf-8") as sink:
        for row in generator:
            rows.append(row)
            sink.write(encode(row) + "\n")
            sink.flush()
            print(f"{len(rows):3} {row['case_id']} {row['variant']} {row.get('error', 'ok')}", flush=True)
    render_reports(output, args, provenance(args, args.manifest, rows, source_sha256), rows)
    print(f"Report: {output.resolve()}")
    return min(1, sum(row.get("error") is not None for row in rows))


def render_reports(output, settings, metadata, rows):
    stats = summarize(settings, rows)
    payload = {"metadata": metadata, "variants": stats, "selection": compare(settings, stats)}
    write_json(output / "summary.json", payload)
    if stats:
        with (output / "summary.csv").open("w", encoding="utf-8", newline="") as sink:
            rows_for_csv = [{key: value for key, value in row.items() if not isinstance(value, dict)} for row in stats]
            writer = csv.DictWriter(sink, fieldnames=list(rows_for_csv[0]))
            writer.writeheader()
            writer.writerows(rows_for_csv)
    write_markdown(output / "summary.md", payload)
    write_dashboard(output / "dashboard.html", payload)


def rebuild(output):
    metadata = read_manifest(output / "summary.json")["metadata"]
    metadata["report_rebuilt_at_utc"] = utc_now()
    rows = [json.loads(line) for line in (output / "rows.jsonl").read_text(encoding="utf-8").splitlines() if line]
    settings = argparse.Namespace(command=metadata["command"], rate_per_hour=metadata["rate_per_hour"])
    render_reports(output, settings, metadata, rows)
    print(f"Report rebuilt from existing rows: {output.resolve()}")
    return 0


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    retrieval = sub.add_parser("retrieval", help="Run the same query cases across baseline and retrieval variants")
    caption = sub.add_parser("caption", help="Compare prompt schemas on a manifest of image crops")
    report = sub.add_parser("report", help="Rebuild aggregate and dashboard from an existing benchmark directory")
    report.add_argument("directory", type=Path)
    for command in (retrieval, caption):
        command.add_argument("--manifest", type=Path, help="Private JSON manifest containing cases or crops")
        command.add_argument("--output", type=Path, help="New report directory, defaults under data/benchmarks/")
        command.add_argument("--seed", type=int, default=42, help="Seed for randomized execution order")
        command.add_argument("--repeat", type=int, default=1)
        command.add_argument("--rate-per-hour", type=float, help="Optional hourly VM rate for active model duration proxy")
        command.add_argument("--currency", default="USD")
        command.add_argument("--debug-inputs", action="store_true", help="Include prompt/caption text in local raw results")
    retrieval.add_argument("--fixture", action="store_true", help="Use deterministic tests and simulated model")
    caption.set_defaults(fixture=False)
    retrieval.add_argument("--library", type=Path, default=ROOT / "data" / "local",
                           help="Read-only copy is taken from the existing library at this path")
    retrieval.add_argument("--top-k", type=int, default=5)
    retrieval.add_argument("--shortlist", type=int, default=30)
    retrieval.add_argument("--verify-limit", type=int, default=12)
    retrieval.add_argument("--variant", choices=[variant_name(item) for item in matrix()], action="append")
    retrieval.add_argument("--controlled", action="store_true", help="Inject identical parsed VI/EN criteria from manifest")
    from footage_search.captions import STYLES

    caption.add_argument("--style", choices=STYLES, action="append")
    args = parser.parse_args()
    if args.command == "report":
        try:
            return rebuild(args.directory)
        except (ValueError, KeyError, OSError) as error:
            parser.exit(2, f"{error}\n")
    if args.repeat < 1:
        parser.error("repeat must be positive")
    if args.command == "retrieval" and (min(args.top_k, args.shortlist) < 1
                                        or args.shortlist > 500 or not 0 <= args.verify_limit <= 12):
        parser.error("repeat and top-k must be positive, shortlist 1–500, verify-limit 0–12")
    if args.rate_per_hour is not None and (not math.isfinite(args.rate_per_hour) or args.rate_per_hour < 0):
        parser.error("hourly rate must be finite and nonnegative")
    try:
        return run(args)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(cli())
