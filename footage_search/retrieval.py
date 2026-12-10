"""Candidate generation for caption retrieval, with persistent versioned indexes."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from math import sqrt
import os
import re
from threading import Lock

from footage_search.captions import facts_for_row
from footage_search.bag_intent import bag_intent, bag_query_terms, bag_verdict
from footage_search.subject_evidence import subject_verdict
from footage_search.upper_body import is_shirtless_query, shirtless_verdict
from footage_search.color_intent import color_variants


METHODS = ("exhaustive", "bm25", "dense", "hybrid")
REPRESENTATIONS = ("whole", "chunk")
_ALIASES = {
    "sweatshirt with a hood": "hoodie", "hooded sweatshirt": "hoodie",
    "upper body clothing": "uppergarment", "lower body clothing": "lowergarment",
    "upper body garment": "uppergarment", "lower body garment": "lowergarment",
    "mobile phone": "phone", "cell phone": "phone", "smartphone": "phone",
    "baseball hat": "baseball cap", "trousers": "pants", "rucksack": "backpack",
    "hand bag": "handbag", "t shirt": "shirt", "tee shirt": "shirt",
    "holding": "hold", "holds": "hold", "carrying": "carry", "carries": "carry",
    "wearing": "wear", "wears": "wear", "grey": "gray", "striped": "stripe",
    "stripes": "stripe", "checkered": "check", "checked": "check",
    "navy": "blue", "azure": "blue", "sneakers": "sneaker", "shoes": "shoe", "jackets": "jacket",
    "cups": "cup", "mugs": "mug",
}
_ALIASES_RE = re.compile(r"\b(?:" + "|".join(map(re.escape, _ALIASES)) + r")\b")
_HAIR_COLOR = re.compile(r"\bblond(?:e)?(?=\s+hair\b)", re.I)
_STOP = set("a an and the is in has on with of to body clothing upper lower wearing person their".split())
_COLORS = set("black white blue red green teal cyan turquoise gray yellow orange pink purple brown beige tan".split())
_QUALIFIERS = _COLORS | set("stripe check dark light long short paper leather plastic".split())
_RELATION_TERMS = {"hold": "holding", "carry": "carrying", "wear": "wearing"}
_UPPER_GARMENTS = set("shirt jacket coat blouse sweater hoodie sweatshirt vest cardigan top".split())
_LOWER_GARMENTS = set("pants jeans shorts skirt leggings".split())
_CLOTHING_GARMENTS = _UPPER_GARMENTS | _LOWER_GARMENTS | {"dress", "gown", "jumpsuit", "robe", "suit", "uniform", "overalls"}
_GENERAL_CLOTHING = {"clothing", "clothes", "garment", "garments"}
_UNSAFE = re.compile(
    r"\b(?:not|no|none|without|absent|hidden|unclear|not visible|occluded|"
    r"possibly|maybe|looks like|on the table|on a table|in the background)\b",
    re.I,
)


@dataclass(frozen=True)
class SearchOptions:
    method: str = "exhaustive"
    representation: str = "chunk"
    dense_language: str = "en"
    shortlist_limit: int = 50
    verify_limit: int = 12
    debug: bool = False

    def __post_init__(self):
        if self.method not in METHODS or self.representation not in REPRESENTATIONS:
            raise ValueError("Phương thức truy xuất hoặc dạng caption không hợp lệ.")
        if self.dense_language not in ("vi", "en"):
            raise ValueError("Ngôn ngữ dense cần là vi hoặc en.")
        if not 1 <= self.shortlist_limit <= 500 or not 0 <= self.verify_limit <= 12:
            raise ValueError("Giới hạn shortlist là 1–500 và xác minh là 0–12 quan sát.")


class RetrievalUnavailable(RuntimeError):
    pass


class E5Embedder:
    def __init__(self):
        self.model_name = os.environ.get("FOOTAGE_EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
        self.revision = os.environ.get("FOOTAGE_EMBEDDING_REVISION")
        self.cache_key = f"e5-v1:{self.model_name}:{self.revision or 'default'}"
        self._model = None
        self._lock = Lock()

    def embed(self, texts, *, kind):
        with self._lock:
            try:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer
                    self._model = SentenceTransformer(
                        self.model_name, device="cpu", revision=self.revision,
                    )
                prefix = "query" if kind == "query" else "passage"
                return self._model.encode(
                    [f"{prefix}: {value}" for value in texts],
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
            except (ImportError, OSError, RuntimeError) as exc:
                raise RetrievalUnavailable(
                    "Không tải được model dense. Kiểm tra extra [retrieval] và cache model E5."
                ) from exc


@lru_cache(maxsize=1)
def default_embedder():
    return E5Embedder()


def canonical(text):
    text = " ".join(re.findall(r"\w+", text.casefold()))
    text = _HAIR_COLOR.sub("yellow", text)
    return _ALIASES_RE.sub(lambda match: _ALIASES[match[0]], text)


def content_words(text):
    return set(canonical(text).split()) - _STOP


def _document_words(text):
    words = content_words(text)
    # A mug is a kind of cup; the reverse is not established by a generic cup.
    if "mug" in words:
        words.add("cup")
    if words & _UPPER_GARMENTS:
        words.add("uppergarment")
    if words & _LOWER_GARMENTS:
        words.add("lowergarment")
    return words


def _digest(text):
    return sha256(text.encode()).hexdigest()


def _documents(rows, representation):
    for row in rows:
        texts = (
            [row["caption"] + " " + row.get("review_caption", "")] if representation == "whole" else
            [f"{fact['relation']} {fact['description']}" for fact in facts_for_row(row)]
        )
        evidence_id = row["evidence_id"]
        for text in texts:
            if text.strip():
                yield (evidence_id, _digest(f"lexical-v5\0{evidence_id}\0{text}"), text)


def _keyword_scores(db, docs, criteria, options, branch_limit):
    table = "pilot_bm25_whole_v4" if options.representation == "whole" else "pilot_bm25_chunk_v4"
    db.execute(f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS {table} USING fts5(
            id UNINDEXED, evidence_id UNINDEXED, tokens, tokenize='unicode61 remove_diacritics 2'
        )
    """)
    db.execute("CREATE TABLE IF NOT EXISTS pilot_bm25_keys(id TEXT PRIMARY KEY)")
    db.execute("CREATE TEMP TABLE pilot_scope(id TEXT PRIMARY KEY)")
    count = 0
    for evidence_id, doc_id, text in docs:
        key = f"{table}:{doc_id}"
        db.execute("INSERT OR IGNORE INTO pilot_scope VALUES (?)", (key,))
        inserted = db.execute("INSERT OR IGNORE INTO pilot_bm25_keys VALUES (?)", (key,))
        if inserted.rowcount:
            normalized = canonical(text)
            generalized = _document_words(text) - set(normalized.split())
            tokens = " ".join([normalized, *sorted(generalized)])
            db.execute(f"INSERT INTO {table} VALUES (?, ?, ?)", (key, evidence_id, tokens))
            count += 1

    rankings = {}
    for label, english in criteria:
        bag_terms = bag_query_terms(label, english)
        terms = ({"shirtless", "bare", "chest", "torso"} if is_shirtless_query(label, english) else
                 bag_terms if bag_terms is not None else
                 content_words(english) - set(_RELATION_TERMS))
        variants = color_variants(label, english)
        if variants:
            terms = set().union(*(content_words(en) - set(_RELATION_TERMS) - {"or"} for _, en in variants))
        if "cup" in terms:
            terms.add("mug")
        if not terms:
            rankings[label] = []
            continue
        query = " OR ".join(f'"{token}"' for token in sorted(terms))
        matches = db.execute(f"""
            SELECT evidence_id
              FROM {table} JOIN pilot_scope ON pilot_scope.id = {table}.id
             WHERE {table} MATCH ?
             ORDER BY bm25({table}), evidence_id
        """, (query,))
        seen = {}
        for row in matches:
            seen[row[0]] = None
            if len(seen) == branch_limit:
                break
        rankings[label] = list(seen)
    return rankings, count


def _unit_vector(values):
    vector = [float(value) for value in values]
    norm = sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm else vector


def _cached_vectors(db, embedder, texts, kind):
    model_key = getattr(embedder, "cache_key", None)
    deduplicated = dict.fromkeys(texts)
    if model_key:
        db.execute("""
            CREATE TABLE IF NOT EXISTS pilot_vectors(
                model TEXT, kind TEXT, digest TEXT, vector TEXT NOT NULL,
                PRIMARY KEY(model, kind, digest)
            )
        """)
        for text in deduplicated:
            row = db.execute(
                "SELECT vector FROM pilot_vectors WHERE model=? AND kind=? AND digest=?",
                (model_key, kind, _digest(text)),
            ).fetchone()
            if row:
                deduplicated[text] = json.loads(row[0])
    missing = [text for text, vector in deduplicated.items() if vector is None]
    if missing:
        encoded = list(embedder.embed(missing, kind=kind))
        if len(encoded) != len(missing):
            raise RetrievalUnavailable("Model dense không trả đủ vector.")
        for text, vector in zip(missing, encoded):
            deduplicated[text] = _unit_vector(vector)
        if model_key:
            db.executemany(
                "INSERT OR IGNORE INTO pilot_vectors VALUES (?,?,?,?)",
                ((model_key, kind, _digest(text), json.dumps(deduplicated[text])) for text in missing),
            )
    return [deduplicated[text] for text in texts], len(missing)


def _dense_scores(db, docs, criteria, options, embedder, branch_limit):
    if not docs:
        return dict.fromkeys((label for label, _ in criteria), []), 0, 0
    queries = []
    for label, english in criteria:
        intent = bag_intent(label, english)
        variants = color_variants(label, english)
        if variants:
            expanded = " or ".join(en for _, en in variants)
            queries.append(f"{label}: {expanded}" if options.dense_language == "vi" else expanded)
        elif intent:
            # Avoid embedding pair as clothing/glasses; rank against the bag family.
            object_terms = " ".join(sorted(intent["types"]))
            attributes = " ".join(sorted(intent["colors"]))
            queries.append(f"{attributes} {object_terms}".strip())
        else:
            query = label if options.dense_language == "vi" else english
            if "cup" in content_words(english):
                query += " cup mug"
            queries.append(query)
    passages, new_passages = _cached_vectors(db, embedder, [doc[2] for doc in docs], "passage")
    queries, new_queries = _cached_vectors(db, embedder, queries, "query")
    rankings = {}
    for (label, _), query in zip(criteria, queries):
        best = {}
        for (evidence_id, _, _), passage in zip(docs, passages):
            if len(passage) != len(query):
                raise RetrievalUnavailable("Kích thước vector truy vấn khác vector bằng chứng.")
            score = sum(q * p for q, p in zip(query, passage))
            if score > 0 and score > best.get(evidence_id, 0):
                best[evidence_id] = score
        rankings[label] = sorted(best, key=lambda key: (-best[key], key))[:branch_limit]
    return rankings, new_passages, new_queries


def retrieve(store, rows, criteria, options, embedder, trace):
    with trace.measure("chunk"):
        docs = list(_documents(rows, options.representation))
    trace.data["counts"]["indexed_documents"] = len(docs)
    bag_query = any(bag_intent(label, english) for label, english in criteria)
    result_limit = min(len(rows), max(options.shortlist_limit, 200)) if bag_query else options.shortlist_limit
    branch_limit = max(options.shortlist_limit * 4, result_limit)
    trace.data["settings"]["query_shortlist_limit"] = result_limit
    trace.data["settings"]["branch_limit"] = branch_limit
    branches = {}
    if options.method in ("bm25", "hybrid"):
        with trace.measure("bm25"), store.connect() as db:
            branches["bm25"], inserted = _keyword_scores(db, docs, criteria, options, branch_limit)
            trace.data["counts"]["bm25_new_documents"] = inserted
    if options.method in ("dense", "hybrid"):
        with trace.measure("dense"), store.connect() as db:
            branches["dense"], passages, queries = _dense_scores(db, docs, criteria, options, embedder, branch_limit)
            trace.data["counts"].update(embedded_passages=passages, embedded_queries=queries)
    with trace.measure("fusion"):
        scores = defaultdict(float)
        for rankings in branches.values():
            for candidates in rankings.values():
                for rank, evidence_id in enumerate(candidates, 1):
                    scores[evidence_id] += 1 / (60 + rank)
        ids = sorted(scores, key=lambda evidence_id: (-scores[evidence_id], evidence_id))
        shortlist = ids[:result_limit]
    if options.debug:
        trace.data["debug"].update(branches=branches, shortlist=shortlist, retrieved=ids)
    for branch, rankings in branches.items():
        trace.data["counts"][f"{branch}_candidates"] = len({item for values in rankings.values() for item in values})
    by_id = {row["evidence_id"]: row for row in rows}
    return [by_id[evidence_id] for evidence_id in shortlist]


def prepare_index(store, rows, method, trace):
    if method == "exhaustive":
        return
    for representation in REPRESENTATIONS:
        options = SearchOptions(method=method, representation=representation)
        docs = list(_documents(rows, representation))
        if method in ("bm25", "hybrid"):
            with trace.measure("bm25_index"), store.connect() as db:
                _, inserted = _keyword_scores(db, docs, [], options, 0)
                counts = trace.data["counts"]
                counts["bm25_new_documents"] = counts.get("bm25_new_documents", 0) + inserted
        if method in ("dense", "hybrid"):
            with trace.measure("dense_index"), store.connect() as db:
                _, count = _cached_vectors(db, default_embedder(), [doc[2] for doc in docs], "passage")
                counts = trace.data["counts"]
                counts["embedded_passages"] = counts.get("embedded_passages", 0) + count


def _primary_words(description):
    primary = re.split(
        r"\b(?:with|featuring|including|on|under|over|inside)\b",
        canonical(description), maxsplit=1,
    )[0]
    return _document_words(primary)


_HATS = {"hat", "hats", "cap", "caps", "beanie", "beret"}
_HEADWEAR = _HATS | {"headwear", "headgear", "hood", "helmet", "headscarf", "hijab", "headband"}


def headwear_verdict(english, facts):
    """Require the headwear type and its own color on one positive wearing fact."""
    tokens = content_words(english)
    relation = next((_RELATION_TERMS[token] for token in _RELATION_TERMS if token in tokens), "wearing")
    required = tokens - _RELATION_TERMS.keys()
    types = required & _HEADWEAR
    if not types:
        return None
    if types & {"headwear", "headgear"}:
        accepted = _HEADWEAR
    elif types & {"hat", "hats"}:
        accepted = _HATS
    elif types & {"cap", "caps"}:
        accepted = {"cap", "caps"}
    else:
        accepted = types
    qualifiers = required - types - _COLORS
    colors = required & _COLORS
    matches, contradictions = [], []
    for fact in facts:
        words = _primary_words(fact["description"])
        if fact["relation"] != relation or not words & accepted or not qualifiers <= words:
            continue
        actual = words & _COLORS
        if not colors or actual == colors:
            matches.append(fact["description"])
        elif len(colors) == len(actual) == 1 and colors.isdisjoint(actual):
            contradictions.append(fact["description"])
    if matches and not contradictions:
        return "match", matches[0]
    if contradictions and not matches:
        return "mismatch", contradictions[0]
    return "unknown", None


def color_verdict(label, english, facts):
    variants = color_variants(label, english)
    if variants is None:
        return None
    safe = [fact for fact in facts if not _UNSAFE.search(fact["description"])]
    decisions = [_rule(en, safe, vi, _colors=False) for vi, en in variants]
    for status, reason, _ in decisions:
        if status == "match":
            return status, reason
    if all(status == "mismatch" for status, _, _ in decisions):
        return "mismatch", decisions[0][1]
    return "unknown", None


def drinkware_verdict(english, facts):
    if not (content_words(english) & {"cup", "mug"}):
        return None
    safe = [fact for fact in facts if not _UNSAFE.search(fact["description"])]
    status, reason, _ = _rule(english, safe)
    return status, reason


def _rule(english, facts, label=None, *, _colors=True):
    color = color_verdict(label or "", english, facts) if _colors else None
    if color is not None:
        return *color, False
    upper_body = shirtless_verdict(label or "", english, facts)
    if upper_body is not None:
        return *upper_body, False
    if label is not None:
        bag = bag_verdict(label, english, facts)
        if bag is not None:
            return bag[0], bag[1], False
    headwear = headwear_verdict(english, facts)
    if headwear is not None:
        return headwear[0], headwear[1], False
    skin_tone = set(canonical(english).split()) & {"light", "dark"}
    requested = set(content_words(english))
    if "skin" in requested and len(skin_tone) == 1:
        matches, contradictions = [], []
        opposite = "dark" if "light" in skin_tone else "light"
        for fact in facts:
            words = set(content_words(fact["description"]))
            if fact["relation"] != "appearance" or "skin" not in words:
                continue
            if skin_tone <= words:
                matches.append(fact["excerpt"])
            elif opposite in words:
                contradictions.append(fact["excerpt"])
        if matches:
            return "match", matches[0], False
        if contradictions:
            return "mismatch", contradictions[0], False
        return "unknown", None, False
    # A generic color-and-clothing request means at least one visible garment,
    # not that the person's entire outfit is that color. Never infer a negative
    # from other garments: the relevant item may be outside the crop.
    raw_words = set(canonical(english).split())
    generic = raw_words & _GENERAL_CLOTHING
    generic_colors = raw_words & _COLORS
    extra = raw_words - _GENERAL_CLOTHING - _COLORS - _RELATION_TERMS.keys() - _STOP
    if generic and len(generic_colors) == 1 and not extra and not (raw_words & {"hold", "carry"}):
        for fact in facts:
            words = _primary_words(fact["description"])
            if (fact["relation"] == "wearing" and words & _CLOTHING_GARMENTS
                    and words & _COLORS == generic_colors):
                return "match", fact["excerpt"], False
        return "unknown", None, False
    required = content_words(english)
    relation = next((_RELATION_TERMS[token] for token in _RELATION_TERMS if token in required), None)
    required.difference_update(_RELATION_TERMS)
    colors = required & _COLORS
    objects = required - _QUALIFIERS
    exact, contrary, possible = [], [], []
    for fact in facts:
        words = _primary_words(fact["description"])
        if (relation and fact["relation"] != relation) or not objects:
            continue
        if not words & objects:
            if "collar" in objects and "collared" in words and (not colors or colors & words):
                possible.append(fact["description"])
            continue
        if colors and len(words & _COLORS) > len(colors):
            continue
        if required <= words:
            exact.append(fact["excerpt"])
        elif colors and len(colors) == 1 and len(words & _COLORS) == 1 and not colors & words and required - colors <= words:
            contrary.append(fact["excerpt"])
        elif not colors or colors & words:
            possible.append(fact["description"])
    if exact:
        return "match", exact[0], False
    if contrary and not exact and not possible:
        return "mismatch", contrary[0], False
    return "unknown", None, bool(possible and not (exact or contrary))


def verify(engine, rows, criteria, options, trace, *, progress=None):
    verdicts, pending = {}, {}
    rules_count = 0
    for row in rows:
        facts = facts_for_row(row)
        evidence_id = row["evidence_id"]
        condition_verdicts = []
        for label, english in criteria:
            if row.get("evidence_overlap_ambiguous"):
                condition_verdicts.append({"label": label, "status": "unknown", "reason": None})
                continue
            subject = subject_verdict(label, english, row["caption"])
            if subject is None:
                status, reason, usable = _rule(english, facts, label)
            else:
                status, reason = subject
                usable = False
            condition_verdicts.append({"label": label, "status": status, "reason": reason})
            if usable:
                pending.setdefault(evidence_id, set()).add(label)
            elif status != "unknown":
                rules_count += 1
        verdicts[evidence_id] = condition_verdicts
    trace.data["counts"]["rule_verdicts"] = rules_count
    eligible = [row for row in rows if row["evidence_id"] in pending]
    selected = eligible[:options.verify_limit]
    trace.data["counts"].update(qwen_eligible=len(eligible), qwen_selected=len(selected))
    if progress and selected:
        progress(65, "verify")
    with trace.measure("qwen_verification"):
        for start in range(0, len(selected), 4):
            batch = selected[start:start + 4]
            labels = set().union(*(pending[row["evidence_id"]] for row in batch))
            decisions = engine.evaluate([criterion for criterion in criteria if criterion[0] in labels], batch)
            for row in batch:
                evidence_id = row["evidence_id"]
                by_label = {
                    item["label"]: item for item in decisions[evidence_id]
                    if item["label"] in pending[evidence_id] and item.get("reason")
                    and not _UNSAFE.search(item["reason"])
                }
                verdicts[evidence_id] = [by_label.get(item["label"], item) for item in verdicts[evidence_id]]
            if progress:
                progress(65 + 25 * (start + len(batch)) // len(selected), "verify")
    if options.debug:
        trace.data["debug"].update(
            qwen=[row["evidence_id"] for row in selected],
            over_budget=[row["evidence_id"] for row in eligible[options.verify_limit:]],
        )
    return verdicts, len(eligible) > len(selected)
