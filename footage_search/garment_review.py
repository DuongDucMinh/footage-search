"""Apply an image review to a single fact without rewriting the source caption."""
from __future__ import annotations

import hashlib
import base64
import json
import re
from collections import OrderedDict
from threading import Lock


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


def verify_candidates(rows, engine, image_loader, *, limit=12):
    """Verify selected garment claims using bounded image calls and a scoped cache.

    Unreviewed claims beyond the budget or unavailable images are removed from
    effective facts for this request. No source observation is mutated.
    """
    calls = 0
    incomplete = False
    output = []
    for source in rows:
        from footage_search.captions import facts_for_row, format_facts
        row = dict(source)
        facts = facts_for_row(row)
        box = row.get('bbox')
        if isinstance(box, str):
            try: box = json.loads(box)
            except (TypeError, ValueError): box = None
        # A thin crop clipped at the edge can be only furniture or another
        # person's clothing; image-model confidence alone cannot prove owner.
        clipped = (isinstance(box, (list, tuple)) and len(box) == 4 and
                   all(isinstance(v, (int, float)) for v in box) and
                   (box[2] - box[0]) < .18 and (box[0] <= .02 or box[2] >= .98))
        reviews = {r['fact_key']: r for r in row.get('garment_reviews', [])}
        effective = []
        images = None
        image_failed = False
        for fact in facts:
            if not garment_fact(fact):
                effective.append(fact)
                continue
            known = reviews.get(fact_key(fact))
            if known is not None:
                if known['status'] == 'match':
                    effective.append(fact)
                continue
            if clipped:
                incomplete = True
                continue
            try:
                if image_failed:
                    incomplete = True
                    continue
                if images is None:
                    try:
                        images = image_loader(row)
                    except Exception:
                        image_failed = True
                        raise
                scene, crop = images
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
                if verdict.get('status') == 'match' and verdict.get('target_confirmed') is True:
                    effective.append(fact)
            except Exception:
                incomplete = True
        row['facts'] = effective
        row['caption'] = format_facts(effective)
        row['garment_reviews'] = row.get('garment_reviews') or [{'status':'request-reviewed'}]
        output.append(row)
    return output, calls, incomplete
