from __future__ import annotations

import json
from pathlib import Path
import re


MANIFEST_PATH = Path(__file__).parent / "fixtures" / "hybrid-pilot.json"


def load_manifest():
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def seed(store, *, style="legacy"):
    """Publish one stable evidence set into an empty fixture store."""
    if style != "legacy":
        from footage_search.captions import parse_caption

    for clip in load_manifest()["clips"]:
        clip_id = clip["id"]
        store.add(clip_id, "school", clip["camera"], f"{clip_id}.mp4",
                  clip["recorded_at"], "synthetic")
        job = store.claim()
        observations = []
        for item in clip["observations"]:
            row = {
                "evidence_id": item["id"],
                "track_id": item["track"],
                "offset_ms": item["offset_ms"],
                "caption": item["caption"],
            }
            if style == "lines":
                row["facts"] = parse_caption("\n".join(item["lines"]), "lines")
            observations.append(row)
        store.publish(job["run_id"], clip_id, 10_000, "full", "{}", "{}", observations)
        # These observations represent current, fully isolated detector crops.
        # Give search the same-frame boxes required by the target-isolation guard.
        tracks = {}
        for index, item in enumerate(observations):
            left = 0.04 + index * 0.18
            tracks.setdefault(str(item["track_id"]), []).append(
                [item["offset_ms"], left, 0.1, left + 0.12, 0.9]
            )
        run_dir = store.root / "runs" / job["run_id"]
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "tracks.json").write_text(json.dumps(tracks), encoding="utf-8")


FIXTURE_VERDICTS = {
    "together": {
        "wearing red jacket": ("match", "red jacket"),
        "wearing blue trousers": ("match", "blue trousers"),
        "holding smartphone": ("match", "Holding a smartphone"),
    },
    "split-red": {"wearing red jacket": ("match", "red jacket")},
    "swapped": {
        "wearing red jacket": ("mismatch", "blue jacket"),
        "wearing blue trousers": ("mismatch", "red trousers"),
    },
    "split-blue": {
        "wearing red jacket": ("mismatch", "black jacket"),
        "wearing blue trousers": ("match", "blue trousers"),
    },
    "hidden": {"wearing red jacket": ("match", "red jacket")},
    "synonym-phone": {"holding smartphone": ("match", "Holding a mobile phone")},
    "different-camera": {
        "wearing blue trousers": ("match", "blue trousers"),
        "holding paper bag": ("match", "Holding a paper bag"),
    },
}


class FixtureEngine:
    """Test double for parse and verify. Its verdicts are independent of retrieval."""

    model = text_model = "fixture-vlm"

    def __init__(self):
        self.queries = []
        self.batches = []
        self._cases = {case["query"]: case["criteria_en"] for case in load_manifest()["cases"]}

    def parse(self, query):
        self.queries.append(query)
        return list(zip(map(str.strip, query.split(",")), self._cases[query], strict=True))

    def evaluate(self, criteria, rows):
        self.batches.append(tuple(row["evidence_id"] for row in rows))
        result = {}
        for row in rows:
            known = FIXTURE_VERDICTS.get(row["evidence_id"], {})
            result[row["evidence_id"]] = [
                {"label": label, "status": status, "reason": reason}
                for label, english in criteria
                for status, reason in (known.get(english, ("unknown", None)),)
            ]
        return result


class FixtureEmbedder:
    """Deterministic stand-in for checking dense and cross-language plumbing."""

    model = "fixture-embedding"
    aliases = {
        "áo khoác": "jacket", "quần": "trousers", "xanh dương": "blue", "đỏ": "red",
        "cầm": "holding", "điện thoại": "phone", "túi giấy": "paper bag",
        "smartphone": "phone", "mobile phone": "phone",
    }
    features = ("jacket", "trousers", "blue", "red", "black", "white", "shirt",
                "holding", "phone", "paper", "bag", "occluded", "table")

    def __init__(self):
        self.calls = []

    def embed(self, texts, *, kind):
        items = list(texts)
        self.calls.append((kind, items))
        vectors = []
        for text in items:
            normalized = text.casefold()
            for source, target in self.aliases.items():
                normalized = normalized.replace(source, target)
            tokens = set(re.findall(r"\w+", normalized))
            vectors.append([float(feature in tokens) for feature in self.features])
        return vectors
