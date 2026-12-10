from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


# Display labels for known MEVA demo sources, scoped like the search filters.
_MEVA_CAMERA_NAMES = {
    ("admin", "G329"): "Cầu thang trong nhà",
    ("bus", "G507"): "Phòng chờ",
    ("school", "G336"): "Đường vòng sân trường",
    ("school", "G421"): "Sảnh trong nhà",
    ("school", "G639"): "Lối đi cạnh tòa nhà",
}


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS clips (
                    clip_id TEXT PRIMARY KEY,
                    area TEXT NOT NULL,
                    camera TEXT NOT NULL,
                    label TEXT NOT NULL,
                    recorded_at TEXT,
                    source TEXT NOT NULL,
                    published_run TEXT
                );
                CREATE TABLE IF NOT EXISTS camera_names (
                    area TEXT NOT NULL,
                    camera TEXT NOT NULL,
                    name TEXT NOT NULL,
                    PRIMARY KEY (area, camera)
                );
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    clip_id TEXT NOT NULL REFERENCES clips(clip_id),
                    status TEXT NOT NULL CHECK(status IN ('queued', 'running', 'ready', 'error')),
                    error TEXT,
                    duration_ms INTEGER,
                    coverage TEXT,
                    stats TEXT,
                    config TEXT
                );
                CREATE INDEX IF NOT EXISTS runs_clip ON runs(clip_id);
                CREATE TABLE IF NOT EXISTS observations (
                    evidence_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    track_id TEXT NOT NULL,
                    offset_ms INTEGER NOT NULL,
                    caption TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS observations_run ON observations(run_id);
                CREATE TABLE IF NOT EXISTS caption_details(
                    evidence_id TEXT PRIMARY KEY REFERENCES observations(evidence_id),
                    caption_style TEXT NOT NULL,
                    caption_raw TEXT NOT NULL,
                    facts TEXT NOT NULL
                );
            """)

            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}
            if "stage" not in columns:
                db.execute("ALTER TABLE runs ADD COLUMN stage TEXT")
            if "analysis_percent" not in columns:
                db.execute("ALTER TABLE runs ADD COLUMN analysis_percent INTEGER")

    def update_progress(self, run_id, stage, analysis_percent=None):
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET stage = ?, analysis_percent = ? WHERE run_id = ? AND status = 'running'",
                (stage, analysis_percent, run_id),
            )

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.root / "library.sqlite3", timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def add(self, clip_id, area, camera, label, recorded_at, source, *, camera_name=None):
        with self.connect() as db:
            if camera_name:
                db.execute("""
                    INSERT INTO camera_names(area, camera, name) VALUES (?, ?, ?)
                    ON CONFLICT(area, camera) DO UPDATE SET name = excluded.name
                """, (area, camera, camera_name))
            db.execute(
                "INSERT INTO clips(clip_id,area,camera,label,recorded_at,source) VALUES(?,?,?,?,?,?)",
                (clip_id, area, camera, label, recorded_at, source),
            )
            self._queue(db, clip_id)

    def _queue(self, db, clip_id):
        run_id = uuid4().hex
        db.execute(
            "INSERT INTO runs(run_id, clip_id, status) VALUES(?, ?, 'queued')", (run_id, clip_id)
        )
        return run_id

    def retry(self, clip_id):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            clip = db.execute("SELECT source FROM clips WHERE clip_id = ?", (clip_id,)).fetchone()
            if clip is None or not (self.root / clip["source"]).is_file():
                raise FileNotFoundError
            latest = db.execute(
                "SELECT status FROM runs WHERE clip_id = ? ORDER BY rowid DESC LIMIT 1",
                (clip_id,),
            ).fetchone()
            if latest["status"] in ("queued", "running"):
                raise ValueError
            return self._queue(db, clip_id)

    def delete_clip(self, clip_id):
        """Delete one inactive clip and its private media and retrieval rows."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            clip = db.execute("SELECT source FROM clips WHERE clip_id = ?", (clip_id,)).fetchone()
            if clip is None:
                raise KeyError(clip_id)
            if db.execute("SELECT 1 FROM runs WHERE clip_id = ? AND status = 'running'", (clip_id,)).fetchone():
                raise ValueError("Video đang xử lý. Hãy đợi xử lý xong trước khi xóa.")
            runs = [row[0] for row in db.execute("SELECT run_id FROM runs WHERE clip_id = ?", (clip_id,))]
            # Never follow database paths outside the application's media directories.
            run_root = (self.root / "runs").resolve()
            run_paths = [(run_root / run).resolve() for run in runs]
            if any(path.parent != run_root for path in run_paths):
                raise ValueError("Đường dẫn video không hợp lệ; không thể xóa.")
            source_root = (self.root / "sources").resolve()
            source = (self.root / clip["source"]).resolve()
            shared = db.execute("SELECT 1 FROM clips WHERE source = ? AND clip_id != ?", (clip["source"], clip_id)).fetchone()
            for path in run_paths:
                if path.exists():
                    shutil.rmtree(path)
            if source.parent == source_root and not shared:
                source.unlink(missing_ok=True)
            evidence_query = "SELECT evidence_id FROM observations WHERE run_id IN (SELECT run_id FROM runs WHERE clip_id = ?)"
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}
            for table in ("pilot_bm25_whole_v4", "pilot_bm25_chunk_v4"):
                if table in tables:
                    if "pilot_bm25_keys" in tables:
                        db.execute(f"DELETE FROM pilot_bm25_keys WHERE id IN (SELECT id FROM {table} WHERE evidence_id IN ({evidence_query}))", (clip_id,))
                    db.execute(f"DELETE FROM {table} WHERE evidence_id IN ({evidence_query})", (clip_id,))
            db.execute(f"DELETE FROM caption_details WHERE evidence_id IN ({evidence_query})", (clip_id,))
            db.execute("DELETE FROM observations WHERE run_id IN (SELECT run_id FROM runs WHERE clip_id = ?)", (clip_id,))
            db.execute("DELETE FROM runs WHERE clip_id = ?", (clip_id,))
            db.execute("DELETE FROM clips WHERE clip_id = ?", (clip_id,))

    def claim(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            job = db.execute("""
                SELECT runs.run_id, clips.* FROM runs JOIN clips USING(clip_id)
                WHERE runs.status = 'queued' ORDER BY runs.rowid LIMIT 1
            """).fetchone()
            if job is not None:
                db.execute("UPDATE runs SET status = 'running' WHERE run_id = ?", (job["run_id"],))
            return dict(job) if job is not None else None

    def recover(self):
        with self.connect() as db:
            db.execute(
                "UPDATE runs SET status = 'error', error = ? WHERE status = 'running'",
                ("Lần xử lý trước bị gián đoạn. Hãy thử lại.",),
            )

    def fail(self, run_id, message):
        with self.connect() as db:
            db.execute("UPDATE runs SET status = 'error', error = ? WHERE run_id = ?", (message, run_id))

    def publish(self, run_id, clip_id, duration_ms, coverage, stats, config, observations):
        with self.connect() as db:
            db.executemany(
                "INSERT INTO observations VALUES (?, ?, ?, ?, ?)",
                ((item["evidence_id"], run_id, item["track_id"], item["offset_ms"], item["caption"])
                 for item in observations),
            )
            db.executemany(
                "INSERT INTO caption_details VALUES (?, ?, ?, ?)",
                ((item["evidence_id"], item.get("caption_style", "free"),
                  item.get("caption_raw", item["caption"]), json.dumps(item["facts"]))
                 for item in observations if item.get("facts") is not None),
            )
            db.execute("""
                UPDATE runs SET status = 'ready', duration_ms = ?, coverage = ?, stats = ?, config = ?
                WHERE run_id = ?
            """, (duration_ms, coverage, stats, config, run_id))
            db.execute("UPDATE clips SET published_run = ? WHERE clip_id = ?", (run_id, clip_id))

    def clips(self):
        with self.connect() as db:
            rows = [
                dict(row)
                for row in db.execute("""
                    SELECT c.clip_id, c.area, c.camera, n.name AS camera_name,
                        c.label, c.recorded_at, c.published_run,
                        j.status, j.error, j.stage, j.analysis_percent, p.duration_ms, p.coverage, p.stats
                    FROM clips c
                    JOIN runs j ON j.rowid = (SELECT MAX(r.rowid) FROM runs r WHERE r.clip_id = c.clip_id)
                    LEFT JOIN runs p ON p.run_id = c.published_run
                    LEFT JOIN camera_names n ON n.area = c.area AND n.camera = c.camera
                    ORDER BY c.area, c.camera, c.label, c.clip_id
                """)
            ]
        for row in rows:
            if row["camera_name"] is None:
                row["camera_name"] = _MEVA_CAMERA_NAMES.get((row["area"], row["camera"]))
        return rows

    def observations(self, run_id):
        with self.connect() as db:
            rows = [dict(row) for row in db.execute("""
                SELECT o.*, d.caption_style, d.caption_raw, d.facts
                FROM observations o LEFT JOIN caption_details d USING(evidence_id)
                WHERE run_id = ? ORDER BY offset_ms, evidence_id
            """, (run_id,))]
        for row in rows:
            if row["facts"] is not None:
                row["facts"] = json.loads(row["facts"])
        return rows

    def track_evidence(self, run_id, evidence_id):
        with self.connect() as db:
            target = db.execute("""
                SELECT o.* FROM observations o JOIN runs r USING(run_id)
                WHERE o.run_id = ? AND o.evidence_id = ? AND r.status = 'ready'
            """, (run_id, evidence_id)).fetchone()
            if target is None:
                return None
            frames = db.execute("""
                SELECT evidence_id, offset_ms FROM observations
                WHERE run_id = ? AND track_id = ?
                ORDER BY ABS(offset_ms - ?), offset_ms, evidence_id LIMIT 12
            """, (run_id, target["track_id"], target["offset_ms"])).fetchall()
            # Duplicate offsets, if present, must not push the selected evidence out of the gallery.
            by_id = {row["evidence_id"]: dict(row) for row in frames}
            by_id[evidence_id] = {"evidence_id": evidence_id, "offset_ms": target["offset_ms"]}
            return target["track_id"], sorted(by_id.values(), key=lambda row: row["offset_ms"])

    def clip_visual(self, clip_id):
        with self.connect() as db:
            return db.execute("""
                SELECT c.source, c.published_run, r.duration_ms FROM clips c
                LEFT JOIN runs r ON r.run_id = c.published_run WHERE c.clip_id = ?
            """, (clip_id,)).fetchone()

    def published(self, run_id, evidence_id=None):
        with self.connect() as db:
            if evidence_id is not None:
                return db.execute(
                    "SELECT 1 FROM observations o JOIN runs r USING(run_id) "
                    "WHERE o.evidence_id = ? AND o.run_id = ? AND r.status = 'ready'",
                    (evidence_id, run_id),
                ).fetchone() is not None
            return db.execute(
                "SELECT 1 FROM runs WHERE run_id = ? AND status = 'ready'", (run_id,)
            ).fetchone() is not None
