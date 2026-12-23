"""Apply an image review to a single fact without rewriting the source caption."""
from __future__ import annotations

import hashlib
import base64
import json
import re
import subprocess
from collections import Counter, OrderedDict, defaultdict
from threading import Lock
from imageio_ffmpeg import get_ffmpeg_exe

from footage_search.captions import facts_for_row, format_facts
from footage_search.retrieval import _COLORS as KNOWN_COLORS, _UPPER_GARMENTS, _primary_words, _rule, _UNSAFE, content_words


def fact_key(fact):
    """A stable key for one exact relation and garment description."""
    data = [str(fact.get("relation", "")).strip().casefold(),
            " ".join(str(fact.get("description", "")).casefold().split())]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def apply_garment_reviews(facts, reviews):
    """Suppress unsupported claims; retain other garments and original facts elsewhere.

    Only a confirmed positive image review keeps a reviewed wearing fact. A
    mismatch or ambiguous review suppresses the claim without inventing a
    negative fact or affecting a different object.
    """
    latest = {review["fact_key"]: review for review in reviews}
    effective = []
    for fact in facts:
        review = latest.get(fact_key(fact))
        if review is None or review["status"] == "match":
            effective.append(fact)
    return effective


def garment_fact(fact):
    return fact.get("relation") == "wearing" and bool(re.search(
        r"\b(?:shirts?|t-shirts?|jackets?|coats?|blouses?|sweaters?|hoodies?|"
        r"pants|trousers|jeans|shorts|skirts?|dresses?|tops?|vests?|uniforms?)\b",
        fact.get("description", ""), re.I))


_cache = OrderedDict()
_cache_lock = Lock()

_COLORS = {
    "trắng": "white", "đen": "black", "đỏ": "red", "vàng": "yellow", "cam": "orange",
    "nâu": "brown", "hồng": "pink", "tím": "purple", "xám": "gray", "ghi": "gray",
    "be": "beige", "xanh lá": "green", "xanh lá cây": "green", "xanh dương": "blue",
    "xanh da trời": "blue", "xanh nước biển": "blue",
}
_MIXED_OWNER = re.compile(
    r"\b(?:another (?:person|man|woman)|someone else|other person|in the background|"
    r"(?:person|man|woman) behind|behind (?:the )?(?:subject|target|person))\b", re.I,
)


def color_garment_criterion(criteria):
    """Allow only a simple, aligned garment and colour, never a compound or negation."""
    if not criteria or len(criteria) != 1:
        return None
    label, english = criteria[0]
    match = re.fullmatch(
        r"(?:người )?(?:mặc )?(áo|quần) (?:màu )?(.+)", " ".join(label.casefold().split()))
    if not match or (color := _COLORS.get(match[2])) is None:
        return None
    words = content_words(english) - {"wear"}
    category = {"shirt", "uppergarment"} if match[1] == "áo" else {"pants", "lowergarment"}
    if len(words) == 2 and color in words and words & category:
        return label, english
    return None


def _matching_claims(facts, criterion):
    # Use the same primary-object and colour semantics as final verification.
    # A legacy excerpt can span several objects, only one of which was reviewed.
    label, english = criterion
    for fact in facts:
        description = fact["description"]
        if (fact["relation"] != "wearing" or _UNSAFE.search(description)
                or _MIXED_OWNER.search(description)):
            continue
        claim = dict(fact, excerpt=description)
        if _rule(english, [claim], label)[0] == "match":
            yield claim


def _contradicted_loop(crop, description):
    """A repeated caption can pick up a neighbour's shirt. Abstain on strong conflict only."""
    words = content_words(description)
    colors = words & {"white", "black"}
    if len(colors) != 1 or not words & {"shirt", "uppergarment"}:
        return False
    # Use a small central swatch. For seated/close-up people the torso can be
    # considerably lower in the crop than for a standing person.
    result = subprocess.run([
        get_ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0",
        "-vf", "scale=32:32,crop=14:12:9:11,format=gray", "-frames:v", "1",
        "-f", "rawvideo", "pipe:1",
    ], input=crop, capture_output=True, timeout=5, check=True)
    pixels = result.stdout
    if len(pixels) != 14 * 12:
        raise ValueError("Missing torso pixels")
    # Require both a strongly opposite median and absence of the claimed
    # brightness anywhere in this swatch. Never infer a positive from pixels.
    median = sorted(pixels)[len(pixels) // 2]
    if "white" in colors:
        return median < 65 and max(pixels) < 175
    return median > 190 and min(pixels) > 80


def _white_outside_torso(crop):
    """Abstain if white is visible in the crop but absent from its upper centre."""
    result = subprocess.run([
        get_ffmpeg_exe(), "-loglevel", "error", "-i", "pipe:0",
        "-vf", "scale=32:32,format=rgb24", "-frames:v", "1",
        "-f", "rawvideo", "pipe:1",
    ], input=crop, capture_output=True, timeout=5, check=True)
    if len(result.stdout) != 32 * 32 * 3:
        raise ValueError("Missing colour pixels")
    white = torso = 0
    pixels = iter(result.stdout)
    for index, rgb in enumerate(zip(pixels, pixels, pixels)):
        if min(rgb) >= 140 and max(rgb) - min(rgb) <= 30:
            white += 1
            y, x = divmod(index, 32)
            if 8 <= y < 16 and 10 <= x < 22:
                torso += 1
    # Require a visible competing patch (5% of crop), with very little
    # support in the torso (under 10%). Dim crops alone are inconclusive.
    return white >= .05 * 32 * 32 and torso < .10 * 8 * 12


def _frame_rank(row):
    return (-row.get("evidence_quality", 1.0), row.get("offset_ms", 0), row.get("evidence_id", ""))


def possible_black_top(directory, row):
    """Corroborate an unspecific dark top without asserting an exact shade."""
    if row.get("crop_overlap", 1.0) >= .25:
        return False
    for fact in facts_for_row(row):
        description = fact["description"]
        if fact["relation"] != "wearing" or _UNSAFE.search(description) or _MIXED_OWNER.search(description):
            continue
        words = _primary_words(description)
        if "dark" in words and words & _UPPER_GARMENTS and not words & KNOWN_COLORS:
            break
    else:
        return False
    path = directory / (row["evidence_id"] + ".jpg")
    if not path.is_file():
        return False
    try:
        import cv2
        import numpy as np
    except ImportError:
        return False
    image = cv2.imread(str(path))
    if image is None or min(image.shape[:2]) < 32:
        return False
    torso = cv2.resize(image, (32, 32), interpolation=cv2.INTER_AREA)[9:17, 10:22]
    neutral_dark = (torso.max(axis=2) <= 72) & (np.ptp(torso, axis=2) <= 19)
    return float(neutral_dark.mean()) >= .75


def _review_order(rows):
    # Retain the shortlist's allocation of slots to each track, but use
    # the best tie-break candidate for that track first.
    slots = defaultdict(list)
    for index, row in enumerate(rows):
        if row.get("run_id") is not None and row.get("track_id") is not None:
            slots[row["run_id"], row["track_id"]].append(index)
    order = list(range(len(rows)))
    for indices in slots.values():
        for slot, index in zip(indices, sorted(indices, key=lambda i: _frame_rank(rows[i]))):
            order[slot] = index
    return order


def verify_candidates(rows, engine, image_loader, *, limit=12, color_criterion=None):
    """Verify selected garment claims using bounded image calls and a scoped cache.

    Unreviewed claims beyond the budget or unavailable images are removed from
    effective facts for this request. No source observation is mutated.
    """
    calls = 0
    incomplete = False
    output = [None] * len(rows)
    confirmed = {}
    words = content_words(color_criterion[1]) if color_criterion else set()
    white_top = "white" in words and bool(words & {"shirt", "uppergarment"})
    for index in (_review_order(rows) if color_criterion else range(len(rows))):
        row = dict(rows[index])
        facts = facts_for_row(row)
        repetitions = Counter(fact_key(fact) for fact in facts)
        # For a single criterion a confirmed hit already has the maximum
        # score. A later, lower-ranked observation could not replace it.
        identity = (row.get("run_id"), row.get("track_id"))
        rank = _frame_rank(row)
        if color_criterion:
            if identity in confirmed and confirmed[identity] <= rank:
                facts = []
            else:
                facts = _matching_claims(facts, color_criterion)
        facts = {fact_key(fact):fact for fact in facts}.values()
        box = row.get('bbox')
        if isinstance(box, str):
            try: box = json.loads(box)
            except (TypeError, ValueError): box = None
        # A thin crop clipped at the edge can be only furniture or another
        # person's clothing; image-model confidence alone cannot prove owner.
        numeric_box = (isinstance(box, (list, tuple)) and len(box) == 4 and
                       all(isinstance(v, (int, float)) for v in box))
        clipped = (numeric_box and
                   (box[2] - box[0]) < .18 and (box[0] <= .02 or box[2] >= .98))
        check_torso = (white_top and numeric_box and row.get("overlap_detected") and
                       0 < (box[2] - box[0]) * (box[3] - box[1]) < .10)
        reviews = {r['fact_key']: r for r in row.get('garment_reviews', [])}
        effective = []
        images = None
        image_failed = False
        for fact in facts:
            if not color_criterion and not garment_fact(fact):
                effective.append(fact)
                continue
            known = reviews.get(fact_key(fact))
            if known is not None:
                if known['status'] == 'match' and not (
                        color_criterion and _MIXED_OWNER.search(known.get('reason') or '')):
                    effective.append(fact)
                continue
            if clipped or (color_criterion and row.get("evidence_overlap_ambiguous")):
                incomplete = True
                continue
            try:
                if image_failed:
                    incomplete = True
                    continue
                if images is None:
                    try:
                        images = image_loader(row)
                        if check_torso and _white_outside_torso(images[1]):
                            incomplete = image_failed = True
                            continue
                    except Exception:
                        image_failed = True
                        raise
                scene, crop = images
                if repetitions[fact_key(fact)] >= 3 and _contradicted_loop(crop, fact["description"]):
                    incomplete = True
                    continue
                key = (hashlib.sha256(scene).hexdigest(), hashlib.sha256(crop).hexdigest(),
                       fact_key(fact), getattr(engine, 'model', ''), 'garment-v1')
                with _cache_lock:
                    verdict = _cache.get(key)
                if verdict is None:
                    if calls >= limit:
                        incomplete = True
                        continue
                    calls += 1
                    verdict = engine.review_garment(base64.b64encode(scene).decode(),
                                                   base64.b64encode(crop).decode(), fact['description'])
                    with _cache_lock:
                        _cache[key] = verdict
                        _cache.move_to_end(key)
                        while len(_cache) > 512:
                            _cache.popitem(last=False)
                if (verdict.get('status') == 'match' and verdict.get('target_confirmed') is True
                        and not (color_criterion and _MIXED_OWNER.search(verdict.get('reason') or ''))):
                    effective.append(fact)
            except Exception:
                incomplete = True
        row['facts'] = effective
        if color_criterion and effective and None not in identity and not row.get("evidence_overlap_ambiguous"):
            confirmed[identity] = rank
        row['caption'] = format_facts(effective)
        row['garment_reviews'] = row.get('garment_reviews') or [{'status':'request-reviewed'}]
        output[index] = row
    return output, calls, incomplete
