"""Durable cloud side of live sessions (SQLite stays on the VPS filesystem)."""
from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import zlib
from threading import RLock
from uuid import uuid4


class LiveConflict(RuntimeError):
    pass


class LiveNotFound(RuntimeError):
    pass


class LiveCapacityError(RuntimeError):
    pass


class LiveTrackingUnavailable(RuntimeError):
    pass


class LiveStore:
    """SQLite metadata and atomically committed media for one live archive."""

    def __init__(self, root: Path, *, min_free_bytes=None, disk_usage=None):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.media = self.root / "media"
        self.media.mkdir(exist_ok=True)
        self.lock = RLock()
        self.min_free_bytes=int(min_free_bytes if min_free_bytes is not None else os.environ.get("LIVE_MIN_FREE_BYTES","536870912"))
        self.disk_usage=disk_usage or shutil.disk_usage
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS sessions(
                    session_id TEXT PRIMARY KEY, area TEXT NOT NULL, camera TEXT NOT NULL,
                    camera_name TEXT, label TEXT NOT NULL, recorded_at TEXT,
                    video_mime_type TEXT NOT NULL DEFAULT 'video/webm', chunk_duration_ms INTEGER NOT NULL DEFAULT 2000,
                    status TEXT NOT NULL, started_at TEXT NOT NULL, stopped_at TEXT,
                    version INTEGER NOT NULL DEFAULT 0, media_uploaded_until_ms INTEGER NOT NULL DEFAULT 0,
                    published_through_ms INTEGER NOT NULL DEFAULT 0,
                    stats TEXT NOT NULL DEFAULT '{}', error TEXT
                );
                CREATE TABLE IF NOT EXISTS segments(
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    seq INTEGER NOT NULL, digest TEXT NOT NULL, start_ms INTEGER NOT NULL,
                    end_ms INTEGER NOT NULL, path TEXT NOT NULL, size INTEGER NOT NULL,
                    PRIMARY KEY(session_id,seq)
                );
                CREATE TABLE IF NOT EXISTS live_windows(
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    window_seq INTEGER NOT NULL, start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'open', pending INTEGER NOT NULL DEFAULT 0,
                    admitted INTEGER NOT NULL DEFAULT 0, skipped INTEGER NOT NULL DEFAULT 0,
                    skip_reasons TEXT NOT NULL DEFAULT '{}', version INTEGER, requested_end_ms INTEGER,
                    PRIMARY KEY(session_id,window_seq)
                );
                CREATE TABLE IF NOT EXISTS observations(
                    evidence_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    track_id TEXT NOT NULL, offset_ms INTEGER NOT NULL, caption TEXT NOT NULL,
                    caption_raw TEXT NOT NULL, caption_style TEXT NOT NULL, facts TEXT,
                    segment_seq INTEGER, bbox TEXT, crop_path TEXT, scene_path TEXT,
                    version INTEGER NOT NULL DEFAULT 0, window_seq INTEGER NOT NULL DEFAULT 0,
                    overlap_detected INTEGER NOT NULL DEFAULT 1,
                    UNIQUE(session_id,evidence_id)
                );
                CREATE TABLE IF NOT EXISTS candidate_jobs(
                    evidence_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    track_id TEXT NOT NULL, offset_ms INTEGER NOT NULL, window_seq INTEGER NOT NULL,
                    payload TEXT NOT NULL, crop_path TEXT NOT NULL, scene_path TEXT NOT NULL,
                    crop_sha TEXT NOT NULL, scene_sha TEXT NOT NULL, created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tracking_generations(
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    generation_id TEXT NOT NULL, last_batch_seq INTEGER NOT NULL DEFAULT -1,
                    last_through_ms INTEGER NOT NULL DEFAULT -1, version INTEGER NOT NULL DEFAULT 0,
                    kind TEXT NOT NULL DEFAULT 'capture', complete INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(session_id,generation_id)
                );
                CREATE TABLE IF NOT EXISTS tracking_batches(
                    session_id TEXT NOT NULL, generation_id TEXT NOT NULL, batch_seq INTEGER NOT NULL,
                    start_ms INTEGER NOT NULL, through_ms INTEGER NOT NULL, payload_sha TEXT NOT NULL,
                    samples_zlib BLOB NOT NULL, version INTEGER NOT NULL,
                    PRIMARY KEY(session_id,generation_id,batch_seq),
                    FOREIGN KEY(session_id,generation_id) REFERENCES tracking_generations(session_id,generation_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS tracking_batches_version
                    ON tracking_batches(session_id,generation_id,version);
                CREATE TABLE IF NOT EXISTS tracking_anchors(
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    evidence_id TEXT NOT NULL REFERENCES observations(evidence_id) ON DELETE CASCADE,
                    generation_id TEXT NOT NULL, track_id TEXT NOT NULL,
                    anchor_offset_ms INTEGER NOT NULL, iou REAL NOT NULL,
                    provenance TEXT NOT NULL DEFAULT 'unique_bbox_anchor',
                    PRIMARY KEY(session_id,evidence_id),
                    FOREIGN KEY(session_id,generation_id) REFERENCES tracking_generations(session_id,generation_id)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS live_obs_session_version ON observations(session_id,version,offset_ms);
                CREATE INDEX IF NOT EXISTS live_obs_track ON observations(session_id,track_id,offset_ms);
                CREATE TABLE IF NOT EXISTS evidence_reviews(
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    evidence_id TEXT NOT NULL REFERENCES observations(evidence_id) ON DELETE CASCADE,
                    version INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL,
                    model TEXT NOT NULL, crop_sha256 TEXT NOT NULL, scene_sha256 TEXT,
                    target_confirmed INTEGER NOT NULL, prompt_version TEXT NOT NULL,
                    PRIMARY KEY(session_id,evidence_id,version)
                );
                CREATE TABLE IF NOT EXISTS garment_reviews(
                    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
                    evidence_id TEXT NOT NULL REFERENCES observations(evidence_id) ON DELETE CASCADE,
                    version INTEGER NOT NULL, fact_key TEXT NOT NULL, status TEXT NOT NULL,
                    reason TEXT NOT NULL, model TEXT NOT NULL, crop_sha256 TEXT NOT NULL,
                    scene_sha256 TEXT NOT NULL, prompt_version TEXT NOT NULL,
                    PRIMARY KEY(session_id,evidence_id,fact_key,version)
                );
            """)
            columns={row["name"] for row in db.execute("PRAGMA table_info(sessions)")}
            if "video_mime_type" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN video_mime_type TEXT NOT NULL DEFAULT 'video/webm'")
            if "chunk_duration_ms" not in columns:
                db.execute("ALTER TABLE sessions ADD COLUMN chunk_duration_ms INTEGER NOT NULL DEFAULT 2000")
            columns={row["name"] for row in db.execute("PRAGMA table_info(live_windows)")}
            if "requested_end_ms" not in columns:
                db.execute("ALTER TABLE live_windows ADD COLUMN requested_end_ms INTEGER")
            columns={row["name"] for row in db.execute("PRAGMA table_info(observations)")}
            if "overlap_detected" not in columns:
                # Existing live captions have no proof that other boxes were
                # checked, so treat them conservatively during search.
                db.execute("ALTER TABLE observations ADD COLUMN overlap_detected INTEGER NOT NULL DEFAULT 1")
            columns={row["name"] for row in db.execute("PRAGMA table_info(tracking_generations)")}
            if "kind" not in columns:
                db.execute("ALTER TABLE tracking_generations ADD COLUMN kind TEXT NOT NULL DEFAULT 'capture'")
            if "complete" not in columns:
                db.execute("ALTER TABLE tracking_generations ADD COLUMN complete INTEGER NOT NULL DEFAULT 0")
            columns={row["name"] for row in db.execute("PRAGMA table_info(tracking_anchors)")}
            if "provenance" not in columns:
                db.execute("ALTER TABLE tracking_anchors ADD COLUMN provenance TEXT NOT NULL DEFAULT 'unique_bbox_anchor'")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.root / "live.sqlite3", timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, area, camera, camera_name=None, recorded_at=None, *, video_mime_type="video/webm", chunk_duration_ms=2000):
        self.ensure_capacity(0)
        from datetime import datetime, timezone
        session_id = uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        with self.connect() as db:
            db.execute("INSERT INTO sessions(session_id,area,camera,camera_name,label,recorded_at,video_mime_type,chunk_duration_ms,status,started_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (session_id, area, camera, camera_name, f"Live {camera}", recorded_at,video_mime_type,chunk_duration_ms,"recording", now))
        (self.media / session_id).mkdir(parents=True, exist_ok=True)
        return self.get(session_id)

    def get(self, session_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        return dict(row) if row else None

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM sessions ORDER BY started_at DESC")]

    def ensure_capacity(self, incoming_bytes=0):
        free=self.free_bytes()
        if free-int(incoming_bytes)<self.min_free_bytes:
            raise LiveCapacityError("Cloud live storage is below its reserved free-space threshold.")
        return free

    def free_bytes(self):
        usage=self.disk_usage(self.root)
        return int(getattr(usage,"free",usage))

    def commit_segment(self, session_id, seq, data: bytes, start_ms: int, end_ms: int, digest=None):
        self.ensure_capacity(len(data))
        actual = sha256(data).hexdigest()
        if digest and actual != digest.lower():
            raise ValueError("segment checksum mismatch")
        if start_ms < 0 or end_ms <= start_ms:
            raise ValueError("invalid segment time range")
        with self.lock, self.connect() as db:
            session = db.execute("SELECT status FROM sessions WHERE session_id=?", (session_id,)).fetchone()
            if not session:
                raise LiveNotFound
            old = db.execute("SELECT digest,start_ms,end_ms FROM segments WHERE session_id=? AND seq=?", (session_id,seq)).fetchone()
            if old:
                if old["digest"] != actual or old["start_ms"] != start_ms or old["end_ms"] != end_ms:
                    raise LiveConflict("segment sequence conflicts with committed content")
                return {"seq": seq, "duplicate": True}
            if session["status"] not in ("recording", "finalizing"):
                raise LiveConflict("session no longer accepts media")
            expected = db.execute("SELECT COALESCE(MAX(seq)+1,0) FROM segments WHERE session_id=?", (session_id,)).fetchone()[0]
            if seq != expected:
                raise LiveConflict(f"expected segment sequence {expected}")
            previous_end = db.execute("SELECT end_ms FROM segments WHERE session_id=? ORDER BY seq DESC LIMIT 1",(session_id,)).fetchone()
            expected_start = int(previous_end["end_ms"]) if previous_end else 0
            if start_ms != expected_start:
                raise LiveConflict(f"segment timeline gap: expected start_ms {expected_start}")
            directory = self.media / session_id
            directory.mkdir(parents=True, exist_ok=True)
            name = f"segment-{seq:06d}.mp4"
            target = directory / name
            temporary = directory / (name + ".tmp")
            with temporary.open("wb") as output:
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(target)
            self._fsync_dir(directory)
            db.execute("INSERT INTO segments VALUES(?,?,?,?,?,?,?)", (session_id,seq,actual,start_ms,end_ms,name,len(data)))
            db.execute("UPDATE sessions SET media_uploaded_until_ms=MAX(media_uploaded_until_ms,?) WHERE session_id=?", (end_ms,session_id))
        self.finalize_pending_windows(session_id)
        return {"seq": seq, "duplicate": False}

    def publish_observation(self, session_id, item):
        """Store caption completion as unpublished until its window closes."""
        evidence_id = item.get("evidence_id") or uuid4().hex
        offset = int(item["offset_ms"])
        segment_seq = item.get("segment_seq")
        crop, scene = item.get("crop_jpeg"), item.get("scene_jpeg")
        if not isinstance(crop, bytes) or not isinstance(scene, bytes):
            raise ValueError("crop_jpeg and scene_jpeg bytes are required")
        candidate_paths=[]
        with self.lock, self.connect() as db:
            session = db.execute("SELECT version,status FROM sessions WHERE session_id=?", (session_id,)).fetchone()
            if not session:
                raise LiveNotFound
            if session["status"] not in ("recording","finalizing"):
                raise LiveConflict("session is stopped; late caption cannot be published")
            old = db.execute("SELECT session_id,track_id,offset_ms,caption FROM observations WHERE evidence_id=?", (evidence_id,)).fetchone()
            if old:
                if old["session_id"] != session_id or old["track_id"] != str(item["track_id"]) or old["offset_ms"] != offset or old["caption"] != str(item["caption"]):
                    raise LiveConflict("evidence ID conflicts with previously published content")
                pending=db.execute("SELECT crop_path,scene_path,window_seq FROM candidate_jobs WHERE evidence_id=?",(evidence_id,)).fetchone()
                if pending:
                    db.execute("DELETE FROM candidate_jobs WHERE evidence_id=?",(evidence_id,))
                    db.execute("UPDATE live_windows SET pending=MAX(0,pending-1) WHERE session_id=? AND window_seq=?",(session_id,pending["window_seq"]))
                    candidate_paths=[self.media/session_id/pending["crop_path"],self.media/session_id/pending["scene_path"]]
                return {"evidence_id": evidence_id, "duplicate": True}
            window_seq = int(item.get("window_seq", offset // 5000))
            window = db.execute("SELECT * FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
            if not window or window["state"] not in ("open", "closing"):
                raise LiveConflict("caption window is absent or already closed")
            segment = db.execute("SELECT seq FROM segments WHERE session_id=? AND start_ms<=? AND end_ms>? ORDER BY seq LIMIT 1",(session_id,offset,offset)).fetchone()
            if not segment:
                raise LiveConflict("evidence media segment has not been committed")
            if segment_seq is not None and int(segment_seq)!=int(segment["seq"]):
                raise LiveConflict("evidence segment does not match its PTS offset")
            segment_seq=int(segment["seq"])
            # Duplicate evidence IDs are idempotent only for the same session and content.
            directory = self.media / session_id
            directory.mkdir(parents=True, exist_ok=True)
            crop_name, scene_name = f"{evidence_id}.crop.jpg", f"{evidence_id}.scene.jpg"
            for name, data in ((crop_name,crop),(scene_name,scene)):
                target, temporary = directory / name, directory / (name + ".tmp")
                with temporary.open("wb") as output:
                    output.write(data); output.flush(); os.fsync(output.fileno())
                temporary.replace(target)
            self._fsync_dir(directory)
            db.execute("""INSERT INTO observations(evidence_id,session_id,track_id,offset_ms,caption,caption_raw,caption_style,facts,segment_seq,bbox,crop_path,scene_path,version,window_seq,overlap_detected)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0,?,?)""",(
                evidence_id,session_id,str(item["track_id"]),offset,str(item["caption"]),str(item.get("caption_raw",item["caption"])),
                str(item.get("caption_style","free")),json.dumps(item.get("facts")) if item.get("facts") is not None else None,
                segment_seq,json.dumps(item.get("bbox")) if item.get("bbox") is not None else None,crop_name,scene_name,window_seq,
                int(bool(item.get("overlap_detected", True)))))
            pending=db.execute("SELECT crop_path,scene_path FROM candidate_jobs WHERE evidence_id=?",(evidence_id,)).fetchone()
            if pending:
                db.execute("DELETE FROM candidate_jobs WHERE evidence_id=?",(evidence_id,))
                candidate_paths=[self.media/session_id/pending["crop_path"],self.media/session_id/pending["scene_path"]]
            # Admission is counted by accept_candidate; publication only resolves
            # the pending job and must not count the same candidate again.
            db.execute("UPDATE live_windows SET pending=MAX(0,pending-1) WHERE session_id=? AND window_seq=?",(session_id,window_seq))
        for path in candidate_paths:
            path.unlink(missing_ok=True)
        return {"evidence_id":evidence_id,"version":None,"duplicate":False}

    def accept_candidate(self, session_id, item, crop: bytes, scene: bytes):
        from time import time
        evidence_id=str(item.get("evidence_id") or uuid4().hex)
        if not evidence_id.isalnum() or len(evidence_id)>64:
            raise ValueError("invalid candidate ID")
        if not crop or not scene:
            raise ValueError("candidate images are empty")
        self.ensure_capacity(len(crop)+len(scene))
        window_seq=int(item["window_seq"])
        with self.lock, self.connect() as db:
            session=db.execute("SELECT status FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not session:
                raise LiveNotFound
            if session["status"]!="recording":
                raise LiveConflict("session is finalizing or stopped")
            window=db.execute("SELECT state FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
            if not window or window["state"]!="open":
                raise LiveConflict("candidate window is absent or closed")
            old=db.execute("SELECT session_id,track_id,offset_ms,crop_sha,scene_sha FROM candidate_jobs WHERE evidence_id=?",(evidence_id,)).fetchone()
            obs=db.execute("SELECT session_id,track_id,offset_ms,crop_path,scene_path FROM observations WHERE evidence_id=?",(evidence_id,)).fetchone()
            if old or obs:
                existing=old or obs
                if existing["session_id"]!=session_id or existing["track_id"]!=str(item["track_id"]) or existing["offset_ms"]!=int(item["offset_ms"]):
                    raise LiveConflict("candidate ID conflicts with existing evidence")
                if old and (old["crop_sha"]!=sha256(crop).hexdigest() or old["scene_sha"]!=sha256(scene).hexdigest()):
                    raise LiveConflict("candidate ID conflicts with previously queued images")
                if obs:
                    directory=self.media/session_id
                    for name,data in ((obs["crop_path"],crop),(obs["scene_path"],scene)):
                        if not name or not (directory/name).is_file() or sha256((directory/name).read_bytes()).hexdigest()!=sha256(data).hexdigest():
                            raise LiveConflict("candidate ID conflicts with previously published images")
                return {"evidence_id":evidence_id,"duplicate":True}
            metadata={key:value for key,value in item.items() if key not in ("crop_jpeg_b64","scene_jpeg_b64")}
            crop_path=f"candidate-{evidence_id}.crop.jpg"; scene_path=f"candidate-{evidence_id}.scene.jpg"
            directory=self.media/session_id; directory.mkdir(parents=True,exist_ok=True)
            for name,data in ((crop_path,crop),(scene_path,scene)):
                target=directory/name; temp=directory/(name+".tmp")
                with temp.open("wb") as out:
                    out.write(data); out.flush(); os.fsync(out.fileno())
                temp.replace(target)
            self._fsync_dir(directory)
            db.execute("INSERT INTO candidate_jobs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (evidence_id,session_id,str(item["track_id"]),int(item["offset_ms"]),window_seq,
                        json.dumps(metadata),crop_path,scene_path,sha256(crop).hexdigest(),sha256(scene).hexdigest(),time()))
            db.execute("UPDATE live_windows SET pending=pending+1,admitted=admitted+1 WHERE session_id=? AND window_seq=?",(session_id,window_seq))
        return {"evidence_id":evidence_id,"duplicate":False}

    def pending_candidates(self):
        with self.connect() as db:
            rows=[dict(row) for row in db.execute(
                "SELECT candidate_jobs.*,sessions.status AS session_status "
                "FROM candidate_jobs JOIN sessions USING(session_id) ORDER BY created_at,evidence_id")]
        result=[]
        for row in rows:
            if row["session_status"] not in ("recording","finalizing"):
                # Stopped sessions are never restored into the caption scheduler.
                # Expire only unpublished candidate rows and their image files.
                self.fail_candidate(row["session_id"],row["evidence_id"],"recovered_after_stop")
                continue
            try:
                directory=self.media/row["session_id"]
                crop=(directory/row["crop_path"]).read_bytes(); scene=(directory/row["scene_path"]).read_bytes()
                if sha256(crop).hexdigest()!=row["crop_sha"] or sha256(scene).hexdigest()!=row["scene_sha"]:
                    self.fail_candidate(row["session_id"],row["evidence_id"],"candidate_corrupt")
                    continue
                result.append({"session_id":row["session_id"],"body":json.loads(row["payload"]),"crop":crop,"scene":scene})
            except OSError:
                self.fail_candidate(row["session_id"],row["evidence_id"],"candidate_media_missing")
        return result

    def fail_candidate(self, session_id, evidence_id, reason):
        with self.connect() as db:
            row=db.execute("SELECT crop_path,scene_path,window_seq FROM candidate_jobs WHERE evidence_id=? AND session_id=?",(evidence_id,session_id)).fetchone()
            if not row:
                return None
            db.execute("DELETE FROM candidate_jobs WHERE evidence_id=?",(evidence_id,))
            win=db.execute("SELECT skip_reasons FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,row["window_seq"])).fetchone()
            reasons=json.loads(win["skip_reasons"] or "{}") if win else {}
            reasons[reason]=int(reasons.get(reason,0))+1
            db.execute("UPDATE live_windows SET pending=MAX(0,pending-1),skipped=skipped+1,skip_reasons=? WHERE session_id=? AND window_seq=?",
                       (json.dumps(reasons),session_id,row["window_seq"]))
        directory=self.media/session_id
        (directory/row["crop_path"]).unlink(missing_ok=True); (directory/row["scene_path"]).unlink(missing_ok=True)
        return row["window_seq"]

    def candidate_exists(self,session_id,evidence_id):
        with self.connect() as db:
            return db.execute("SELECT 1 FROM candidate_jobs WHERE session_id=? AND evidence_id=?",
                              (session_id,evidence_id)).fetchone() is not None

    def open_window(self, session_id, window_seq, start_ms, end_ms):
        if start_ms < 0 or end_ms <= start_ms:
            raise ValueError("invalid window range")
        with self.connect() as db:
            session=db.execute("SELECT status FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not session:
                raise LiveNotFound
            if session["status"] != "recording":
                raise LiveConflict("session is finalizing or stopped")
            db.execute("INSERT OR IGNORE INTO live_windows(session_id,window_seq,start_ms,end_ms) VALUES(?,?,?,?)",
                       (session_id,window_seq,start_ms,end_ms))
            row=db.execute("SELECT start_ms,end_ms FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
            if row["start_ms"] != start_ms or row["end_ms"] != end_ms:
                raise LiveConflict("window bounds conflict")

    def mark_window_pending(self, session_id, window_seq, count=1):
        with self.connect() as db:
            row=db.execute("SELECT state FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
            if not row or row["state"] != "open":
                raise LiveConflict("window is absent or closed")
            session=db.execute("SELECT status FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not session or session["status"] != "recording":
                raise LiveConflict("session is finalizing or stopped")
            db.execute("UPDATE live_windows SET pending=pending+? WHERE session_id=? AND window_seq=?",(count,session_id,window_seq))

    def finish_pending(self, session_id, window_seq):
        with self.connect() as db:
            db.execute("UPDATE live_windows SET pending=MAX(0,pending-1) WHERE session_id=? AND window_seq=?",
                       (session_id,window_seq))

    def segment_for(self, session_id, offset_ms):
        with self.connect() as db:
            row=db.execute("SELECT seq,start_ms,end_ms FROM segments WHERE session_id=? AND start_ms<=? AND end_ms>? ORDER BY seq LIMIT 1",
                           (session_id,offset_ms,offset_ms)).fetchone()
        return dict(row) if row else None

    def latest_observation_offset(self, session_id, track_id):
        with self.connect() as db:
            row=db.execute("SELECT MAX(offset_ms) AS offset_ms FROM observations WHERE session_id=? AND track_id=?",
                           (session_id,str(track_id))).fetchone()
        return row["offset_ms"] if row and row["offset_ms"] is not None else None

    def set_error(self, session_id, message):
        with self.connect() as db:
            db.execute("UPDATE sessions SET error=? WHERE session_id=?",(str(message)[:1000],session_id))

    def finalize_closing(self, session_id, window_seq):
        with self.connect() as db:
            row=db.execute("SELECT state,pending FROM live_windows WHERE session_id=? AND window_seq=?",
                           (session_id,window_seq)).fetchone()
        if row and row["state"] == "closing" and row["pending"] == 0:
            return self.close_window(session_id,window_seq)
        return None

    def skip_candidate(self, session_id, window_seq, reason):
        with self.connect() as db:
            row=db.execute("SELECT skip_reasons FROM live_windows WHERE session_id=? AND window_seq=? AND state='open'",(session_id,window_seq)).fetchone()
            if row:
                reasons=json.loads(row["skip_reasons"] or "{}")
                reasons[reason]=int(reasons.get(reason,0))+1
                db.execute("UPDATE live_windows SET skipped=skipped+1,skip_reasons=? WHERE session_id=? AND window_seq=?",
                           (json.dumps(reasons),session_id,window_seq))

    def close_window(self, session_id, window_seq, *, partial=False, end_ms=None, reason=None):
        """Atomically publish a completed window and advance only contiguous watermark."""
        with self.connect() as db:
            pending_row=db.execute("SELECT state,pending FROM live_windows WHERE session_id=? AND window_seq=?",
                                   (session_id,window_seq)).fetchone()
            if not pending_row:
                raise LiveNotFound
            if pending_row["state"] == "published":
                return {"version":self.get(session_id)["version"],"published_through_ms":self.get(session_id)["published_through_ms"],"duplicate":True}
            if pending_row["pending"]:
                with self.connect() as update:
                    update.execute("UPDATE live_windows SET state='closing',requested_end_ms=? WHERE session_id=? AND window_seq=?",
                                   (min((self._window_end(session_id,window_seq)),end_ms) if partial and end_ms is not None else self._window_end(session_id,window_seq),session_id,window_seq))
                return {"state":"closing","pending":pending_row["pending"]}
            with self.connect() as media_db:
                bounds=media_db.execute("SELECT start_ms,end_ms FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
                available=media_db.execute("SELECT media_uploaded_until_ms FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            requested_end=min(bounds["end_ms"],end_ms) if partial and end_ms is not None else bounds["end_ms"]
            if not available or int(available["media_uploaded_until_ms"]) < requested_end:
                with self.connect() as update:
                    update.execute("UPDATE live_windows SET state='closing',requested_end_ms=? WHERE session_id=? AND window_seq=?",
                                   (requested_end,session_id,window_seq))
                return {"state":"waiting_media","required_until_ms":requested_end,
                        "uploaded_until_ms":int(available["media_uploaded_until_ms"]) if available else 0}
            # Build the configured FTS index before making the window visible to queries.
            with self.connect() as db:
                raw_rows=[dict(r) for r in db.execute("SELECT * FROM observations WHERE session_id=? AND window_seq=? AND version=0 ORDER BY offset_ms,evidence_id",(session_id,window_seq))]
            if raw_rows:
                from footage_search.retrieval import prepare_index
                from footage_search.tracing import Trace
                for row in raw_rows:
                    row["facts"] = json.loads(row["facts"]) if row["facts"] else None
                prepare_index(self, raw_rows, "bm25", Trace("live_index", session_id=session_id))
        with self.lock, self.connect() as db:
            row=db.execute("SELECT * FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
            if not row:
                raise LiveNotFound
            if row["state"] == "published":
                return {"version":row["version"],"published_through_ms":self.get(session_id)["published_through_ms"],"duplicate":True}
            if row["pending"]:
                db.execute("UPDATE live_windows SET state='closing' WHERE session_id=? AND window_seq=?",(session_id,window_seq))
                return {"state":"closing","pending":row["pending"]}
            session=db.execute("SELECT version,published_through_ms FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            version=int(session["version"])+1
            db.execute("UPDATE observations SET version=? WHERE session_id=? AND window_seq=? AND version=0",(version,session_id,window_seq))
            closed_end = min(row["end_ms"], end_ms) if partial and end_ms is not None else row["end_ms"]
            db.execute("UPDATE live_windows SET state='published',version=?,end_ms=?,skip_reasons=CASE WHEN ? IS NULL THEN skip_reasons ELSE json_set(skip_reasons,'$.window',?) END WHERE session_id=? AND window_seq=?",
                       (version,closed_end,reason,reason,session_id,window_seq))
            watermark=int(session["published_through_ms"])
            # Advance through closed windows by exact adjacent bounds, including explicit partial/empty windows.
            cursor=watermark
            while True:
                closed=db.execute("SELECT window_seq,end_ms FROM live_windows WHERE session_id=? AND start_ms=? AND state='published' ORDER BY window_seq LIMIT 1",(session_id,cursor)).fetchone()
                if not closed:
                    break
                cursor=int(closed["end_ms"])
            db.execute("UPDATE sessions SET version=?,published_through_ms=MAX(published_through_ms,?) WHERE session_id=?",(version,cursor,session_id))
        return {"version":version,"published_through_ms":cursor,"partial":bool(partial),"duplicate":False}

    def finalize_pending_windows(self, session_id):
        with self.connect() as db:
            rows=[dict(row) for row in db.execute("SELECT w.window_seq,w.end_ms,w.requested_end_ms FROM live_windows w JOIN sessions s USING(session_id) WHERE w.session_id=? AND w.state='closing' AND w.pending=0 AND COALESCE(w.requested_end_ms,w.end_ms)<=s.media_uploaded_until_ms ORDER BY w.window_seq",(session_id,))]
        results=[]
        for row in rows:
            requested=row["requested_end_ms"] or row["end_ms"]
            results.append(self.close_window(session_id,row["window_seq"],partial=requested<row["end_ms"],end_ms=requested))
        return results

    def expire_window(self, session_id, window_seq, reason="stop_deadline"):
        paths=[]
        with self.connect() as db:
            row=db.execute("SELECT pending,skip_reasons FROM live_windows WHERE session_id=? AND window_seq=?",
                           (session_id,window_seq)).fetchone()
            if not row:
                return
            count=int(row["pending"])
            reasons=json.loads(row["skip_reasons"] or "{}")
            if count:
                reasons[reason]=int(reasons.get(reason,0))+count
            paths=[self.media/session_id/name for candidate in db.execute(
                "SELECT crop_path,scene_path FROM candidate_jobs WHERE session_id=? AND window_seq=?",
                (session_id,window_seq)) for name in (candidate["crop_path"],candidate["scene_path"])]
            db.execute("DELETE FROM candidate_jobs WHERE session_id=? AND window_seq=?",(session_id,window_seq))
            db.execute("UPDATE live_windows SET pending=0,skipped=skipped+?,skip_reasons=?,state='closing' WHERE session_id=? AND window_seq=?",
                       (count,json.dumps(reasons),session_id,window_seq))
        for path in paths:
            path.unlink(missing_ok=True)

    def _window_end(self, session_id, window_seq):
        with self.connect() as db:
            row=db.execute("SELECT end_ms FROM live_windows WHERE session_id=? AND window_seq=?",(session_id,window_seq)).fetchone()
        if not row:
            raise LiveNotFound
        return int(row["end_ms"])

    def snapshot(self, session_id):
        return self.snapshot_at(session_id,None)

    def record_garment_review(self, session_id, evidence_id, fact_key, status, reason, model,
                              crop_sha256, scene_sha256):
        from footage_search.captions import facts_for_row
        from footage_search.garment_review import fact_key as make_key, garment_fact
        if status not in {"match","mismatch","unknown"} or not reason.strip() or not model.strip():
            raise ValueError("invalid garment review")
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM observations WHERE session_id=? AND evidence_id=? AND version>0",
                           (session_id,evidence_id)).fetchone()
            if row is None:
                raise LiveNotFound
            directory=(self.media/session_id).resolve()
            for name,digest in ((row["crop_path"],crop_sha256),(row["scene_path"],scene_sha256)):
                path=(directory/name).resolve() if name else None
                if not digest or path is None or path.parent!=directory or not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
                    raise LiveConflict("review image checksum does not match evidence")
            source=dict(row);source["facts"]=json.loads(source["facts"]) if source["facts"] else None
            if not any(garment_fact(f) and make_key(f)==fact_key for f in facts_for_row(source)):
                raise LiveConflict("review fact is not an original garment fact")
            values=(status,reason.strip(),model.strip(),crop_sha256,scene_sha256,"garment-v1")
            old=db.execute("SELECT * FROM garment_reviews WHERE session_id=? AND evidence_id=? AND fact_key=? ORDER BY version DESC LIMIT 1",(session_id,evidence_id,fact_key)).fetchone()
            names=("status","reason","model","crop_sha256","scene_sha256","prompt_version")
            if old and tuple(old[name] for name in names)==values:
                return {"version":old["version"],"duplicate":True}
            version=int(db.execute("SELECT version FROM sessions WHERE session_id=?",(session_id,)).fetchone()[0])+1
            db.execute("INSERT INTO garment_reviews VALUES(?,?,?,?,?,?,?,?,?,?)",(session_id,evidence_id,version,fact_key,*values))
            db.execute("UPDATE sessions SET version=? WHERE session_id=?",(version,session_id))
            return {"version":version,"duplicate":False}

    def record_upper_body_review(self, session_id, evidence_id, status, reason, model, crop_sha256,
                                 *, target_confirmed=False, scene_sha256=None):
        """Append a versioned image review; never rewrite published observations."""
        if status not in {"match", "mismatch", "unknown"} or not reason.strip() or not model.strip():
            raise ValueError("invalid upper-body review")
        if status != "unknown" and target_confirmed is not True:
            raise LiveConflict("positive or contrary review requires confirmed target ownership")
        if not isinstance(crop_sha256,str) or len(crop_sha256)!=64:
            raise LiveConflict("review requires a crop checksum")
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM observations WHERE session_id=? AND evidence_id=? AND version>0",
                           (session_id,evidence_id)).fetchone()
            if not row:
                raise LiveNotFound
            directory=(self.media/session_id).resolve()
            for name,digest in ((row["crop_path"],crop_sha256),(row["scene_path"],scene_sha256)):
                if digest is None:
                    continue
                path=(directory/name).resolve() if name else None
                if path is None or path.parent!=directory or not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
                    raise LiveConflict("review image checksum does not match stored evidence")
            if row["overlap_detected"] and status != "unknown" and not scene_sha256:
                raise LiveConflict("legacy or overlapping crop requires a marked-scene review")
            values=(status,reason.strip(),model.strip(),crop_sha256,scene_sha256,int(target_confirmed),"upper-body-v1")
            old=db.execute("SELECT * FROM evidence_reviews WHERE session_id=? AND evidence_id=? ORDER BY version DESC LIMIT 1",
                           (session_id,evidence_id)).fetchone()
            names=("status","reason","model","crop_sha256","scene_sha256","target_confirmed","prompt_version")
            if old and tuple(old[name] for name in names)==values:
                return {"version":old["version"],"duplicate":True}
            version=int(db.execute("SELECT version FROM sessions WHERE session_id=?",(session_id,)).fetchone()[0])+1
            db.execute("INSERT INTO evidence_reviews VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (session_id,evidence_id,version,*values))
            db.execute("UPDATE sessions SET version=? WHERE session_id=?",(version,session_id))
            return {"version":version,"duplicate":False}

    def _snapshot_watermark(self, db, session_id, version):
        windows=[dict(row) for row in db.execute("SELECT start_ms,end_ms,version FROM live_windows WHERE session_id=? AND state='published' AND version<=? ORDER BY start_ms,window_seq",
                                                (session_id,version))]
        cursor=0
        for window in windows:
            if window["start_ms"]!=cursor:
                break
            cursor=window["end_ms"]
        return cursor

    def snapshot_at(self, session_id, version):
        with self.connect() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT version,published_through_ms,media_uploaded_until_ms FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not row:
                raise LiveNotFound
            version = int(row["version"]) if version is None else int(version)
            if version<0 or version>int(row["version"]):
                raise LiveConflict("requested snapshot version is unavailable")
            watermark=self._snapshot_watermark(db,session_id,version)
            rows = [dict(r) for r in db.execute("SELECT * FROM observations WHERE session_id=? AND version>0 AND version<=? AND offset_ms<? ORDER BY offset_ms,evidence_id",(session_id,version,watermark))]
            from footage_search.captions import facts_for_row
            for observation in rows:
                review=db.execute("SELECT * FROM evidence_reviews WHERE session_id=? AND evidence_id=? AND version<=? ORDER BY version DESC LIMIT 1",
                                  (session_id,observation["evidence_id"],version)).fetchone()
                if review is not None:
                    observation["reviews"]=[dict(review)]
                if review is not None and review["status"] in {"match","mismatch"}:
                    fact={"relation":"appearance" if review["status"]=="match" else "wearing",
                          "description":"shirtless" if review["status"]=="match" else "upper-body clothing",
                          "excerpt":review["reason"]}
                    decoded={**observation,"facts":json.loads(observation["facts"]) if observation["facts"] else None}
                    observation["facts"]=json.dumps([*facts_for_row(decoded),fact])
                    observation["review_caption"]="The person is shirtless." if review["status"]=="match" else "The person is wearing upper-body clothing."
                garment_rows=[dict(r) for r in db.execute("SELECT * FROM garment_reviews WHERE session_id=? AND evidence_id=? AND version<=? ORDER BY version",(session_id,observation["evidence_id"],version))]
                if garment_rows:
                    from footage_search.garment_review import apply_garment_reviews
                    decoded={**observation,"facts":json.loads(observation["facts"]) if observation["facts"] else None}
                    observation["facts"]=json.dumps(apply_garment_reviews(facts_for_row(decoded),garment_rows))
                    observation["garment_reviews"]=garment_rows
            session = dict(db.execute("SELECT * FROM sessions WHERE session_id=?",(session_id,)).fetchone())
        session["published_through_ms"] = watermark
        session["version"] = version
        session["media_uploaded_until_ms"] = row["media_uploaded_until_ms"]
        return session, version, rows

    def timeline(self, session_id):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM sessions WHERE session_id=?",(session_id,)).fetchone():
                raise LiveNotFound
            return [dict(row) for row in db.execute("SELECT seq,start_ms,end_ms,size,digest,path FROM segments WHERE session_id=? ORDER BY seq",(session_id,))]

    def append_tracking_batch(self, session_id, generation_id, batch_seq, start_ms, through_ms, samples,
                              *, kind="capture", final=False):
        """Append one immutable, retry-safe compact detector batch."""
        import re
        session_id, generation_id = str(session_id), str(generation_id)
        if not re.fullmatch(r"[0-9a-f]{32}", generation_id):
            raise ValueError("invalid tracking generation ID")
        if kind not in {"capture","backfill"}:
            raise ValueError("tracking kind must be capture or backfill")
        batch_seq, start_ms, through_ms = int(batch_seq), int(start_ms), int(through_ms)
        if batch_seq < 0 or start_ms < 0 or through_ms < start_ms:
            raise ValueError("invalid tracking batch sequence or time range")
        if start_ms % 1000 != 0 or through_ms >= start_ms + 1000:
            raise ValueError("tracking batch must fit its one-second media bucket")
        normalized = []
        last_key = None
        for sample in samples:
            if not isinstance(sample, (list, tuple)) or len(sample) != 6:
                raise ValueError("tracking samples must be [offset_ms,raw_id,x1q,y1q,x2q,y2q]")
            offset, raw_id, x1, y1, x2, y2 = map(int, sample)
            if (offset < start_ms or offset > through_ms or raw_id < 0 or
                    any(value < 0 or value > 65535 for value in (x1,y1,x2,y2)) or
                    x2 <= x1 or y2 <= y1):
                raise ValueError("invalid tracking sample timestamp, ID, or bbox")
            key = (offset, raw_id)
            if last_key is not None and key < last_key:
                raise ValueError("tracking samples must be time/ID ordered")
            if key == last_key:
                raise ValueError("duplicate tracker ID at one sample timestamp")
            last_key = key
            normalized.append([offset, raw_id, x1, y1, x2, y2])
        envelope = {"generation_id":generation_id,"batch_seq":batch_seq,"kind":kind,
                    "final":bool(final),"start_ms":start_ms,"through_ms":through_ms,"samples":normalized}
        canonical = json.dumps(envelope, separators=(",",":"), sort_keys=True).encode()
        digest = sha256(canonical).hexdigest()
        packed = zlib.compress(json.dumps(normalized,separators=(",",":")).encode(), level=6)
        self.ensure_capacity(len(packed))

        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            session = db.execute("SELECT status,media_uploaded_until_ms FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not session:
                raise LiveNotFound
            old = db.execute("SELECT payload_sha,version,through_ms FROM tracking_batches WHERE session_id=? AND generation_id=? AND batch_seq=?",
                             (session_id,generation_id,batch_seq)).fetchone()
            if old:
                if old["payload_sha"] != digest or old["through_ms"] != through_ms:
                    raise LiveConflict("tracking batch sequence conflicts with committed content")
                return {"duplicate":True,"batch_seq":batch_seq,"track_version":old["version"],
                        "track_through_ms":old["through_ms"],"accepted_samples":len(normalized),
                        "kind":kind,"complete":bool(final)}
            permitted = (session["status"] in ("recording","finalizing") if kind=="capture"
                         else session["status"] in ("stopped","stopped_partial"))
            if not permitted:
                raise LiveConflict("tracking kind does not match session state")
            if kind=="backfill" and final:
                media_end=int(session["media_uploaded_until_ms"])
                if media_end<=0 or through_ms>media_end or media_end-through_ms>400:
                    raise LiveConflict("backfill final watermark must reach within 400 ms of committed media end")
            state = db.execute("SELECT last_batch_seq,last_through_ms,version,kind,complete FROM tracking_generations WHERE session_id=? AND generation_id=?",
                               (session_id,generation_id)).fetchone()
            if state and (state["kind"]!=kind or state["complete"]):
                raise LiveConflict("tracking generation is complete or has a different kind")
            expected = int(state["last_batch_seq"])+1 if state else 0
            if batch_seq != expected:
                raise LiveConflict(f"expected tracking batch sequence {expected}")
            if state and start_ms <= int(state["last_through_ms"]):
                raise LiveConflict("tracking batch time must advance beyond prior watermark")
            version = int(state["version"])+1 if state else 1
            if state:
                db.execute("UPDATE tracking_generations SET last_batch_seq=?,last_through_ms=?,version=?,complete=? WHERE session_id=? AND generation_id=?",
                           (batch_seq,through_ms,version,int(bool(final)),session_id,generation_id))
            else:
                db.execute("INSERT INTO tracking_generations(session_id,generation_id,last_batch_seq,last_through_ms,version,kind,complete) VALUES(?,?,?,?,?,?,?)",
                           (session_id,generation_id,batch_seq,through_ms,version,kind,int(bool(final))))
            db.execute("INSERT INTO tracking_batches(session_id,generation_id,batch_seq,start_ms,through_ms,payload_sha,samples_zlib,version) VALUES(?,?,?,?,?,?,?,?)",
                       (session_id,generation_id,batch_seq,start_ms,through_ms,digest,packed,version))
        return {"duplicate":False,"batch_seq":batch_seq,"track_version":version,
                "track_through_ms":through_ms,"accepted_samples":len(normalized),
                "kind":kind,"complete":bool(final)}

    def tracking_samples(self, session_id, track_id, *, evidence_id=None, track_version=None, start_ms=None, end_ms=None):
        """Read one exact generation-scoped track at an immutable batch version."""
        import re
        requested_track_id=str(track_id)
        resolved_track_id=requested_track_id
        match = re.fullmatch(r"([0-9a-f]{32}):g([0-9a-f]{32}):([0-9]+)",resolved_track_id)
        linked_anchor=None
        if not match or match.group(1) != str(session_id):
            legacy=re.fullmatch(r"([0-9a-f]{32}):([0-9]+):([0-9]+)",requested_track_id)
            if evidence_id and legacy and legacy.group(1)==str(session_id):
                with self.connect() as db:
                    linked_anchor=db.execute("""SELECT a.generation_id,a.track_id,a.anchor_offset_ms,a.iou,a.provenance,o.track_id AS source_track_id
                        FROM tracking_anchors a JOIN observations o ON o.session_id=a.session_id AND o.evidence_id=a.evidence_id
                        WHERE a.session_id=? AND a.evidence_id=?""",(session_id,evidence_id)).fetchone()
                if linked_anchor is not None and linked_anchor["source_track_id"] == requested_track_id:
                    match=re.fullmatch(r"([0-9a-f]{32}):g([0-9a-f]{32}):([0-9]+)",linked_anchor["track_id"])
                    resolved_track_id=linked_anchor["track_id"]
            if not match or match.group(1)!=str(session_id):
                raise LiveTrackingUnavailable("dense tracking data is unavailable for this legacy track")
        generation_id, raw_id = match.group(2), int(match.group(3))
        if start_ms is not None and int(start_ms) < 0:
            raise ValueError("start_ms must be non-negative")
        if end_ms is not None and int(end_ms) < 0:
            raise ValueError("end_ms must be non-negative")
        if start_ms is not None and end_ms is not None and int(end_ms) <= int(start_ms):
            raise ValueError("end_ms must be greater than start_ms")
        with self.connect() as db:
            db.execute("BEGIN")
            if not db.execute("SELECT 1 FROM sessions WHERE session_id=?",(session_id,)).fetchone():
                raise LiveNotFound
            state = db.execute("SELECT version,last_through_ms,kind,complete FROM tracking_generations WHERE session_id=? AND generation_id=?",
                               (session_id,generation_id)).fetchone()
            if not state:
                raise LiveTrackingUnavailable("dense tracking data is not available for this track")
            version = int(state["version"]) if track_version is None else int(track_version)
            if version < 1 or version > int(state["version"]):
                raise LiveConflict("requested tracking version is unavailable")
            batches = [dict(row) for row in db.execute(
                "SELECT through_ms,samples_zlib,version FROM tracking_batches WHERE session_id=? AND generation_id=? AND version<=? ORDER BY version",
                (session_id,generation_id,version))]
        samples=[]
        for batch in batches:
            for offset, candidate_raw, x1, y1, x2, y2 in json.loads(zlib.decompress(batch["samples_zlib"])):
                if int(candidate_raw) != raw_id:
                    continue
                offset=int(offset)
                if start_ms is not None and offset < int(start_ms):
                    continue
                if end_ms is not None and offset >= int(end_ms):
                    continue
                samples.append({"offset_ms":offset,"track_id":resolved_track_id,
                                "bbox":[round(int(x1)/65535,6),round(int(y1)/65535,6),
                                        round(int(x2)/65535,6),round(int(y2)/65535,6)]})
        through_ms=int(batches[-1]["through_ms"]) if batches else 0
        return {"track_id":resolved_track_id,"source_track_id":requested_track_id,"generation_id":generation_id,
                "track_version":version,"track_through_ms":through_ms,
                "max_gap_ms":500,"kind":state["kind"],
                "complete":bool(state["complete"] and version==int(state["version"])),
                "anchor":{"evidence_id":evidence_id,"offset_ms":linked_anchor["anchor_offset_ms"],
                          "iou":linked_anchor["iou"],"provenance":linked_anchor["provenance"]} if linked_anchor is not None else None,
                "samples":samples}

    def tracking_snapshot(self, session_id):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM sessions WHERE session_id=?",(session_id,)).fetchone():
                raise LiveNotFound
            rows=db.execute("SELECT generation_id,version,last_through_ms,kind,complete FROM tracking_generations WHERE session_id=?",
                            (session_id,)).fetchall()
        return {row["generation_id"]:{"track_version":int(row["version"]),
                "track_through_ms":int(row["last_through_ms"]),"kind":row["kind"],
                "complete":bool(row["complete"])} for row in rows}

    def tracking_anchors_snapshot(self, session_id):
        with self.connect() as db:
            if not db.execute("SELECT 1 FROM sessions WHERE session_id=?",(session_id,)).fetchone():
                raise LiveNotFound
            rows=db.execute("SELECT evidence_id,generation_id,track_id,anchor_offset_ms,iou,provenance FROM tracking_anchors WHERE session_id=?",
                            (session_id,)).fetchall()
        return {row["evidence_id"]:{"generation_id":row["generation_id"],"track_id":row["track_id"],
                "anchor_offset_ms":int(row["anchor_offset_ms"]),"iou":float(row["iou"]),
                "provenance":row["provenance"]} for row in rows}

    def snapshots(self, session_ids):
        unique=list(dict.fromkeys(str(value) for value in session_ids))
        if not unique:
            return {}
        placeholders=','.join('?' for _ in unique)
        result={}
        with self.connect() as db:
            db.execute("BEGIN")
            sessions={row["session_id"]:dict(row) for row in db.execute(
                f"SELECT session_id,version FROM sessions WHERE session_id IN ({placeholders})",unique)}
            tracking={}
            for row in db.execute(
                f"SELECT session_id,generation_id,version,last_through_ms,kind,complete FROM tracking_generations WHERE session_id IN ({placeholders})",unique):
                tracking.setdefault(row["session_id"],{})[row["generation_id"]]={
                    "track_version":int(row["version"]),"track_through_ms":int(row["last_through_ms"]),
                    "kind":row["kind"],"complete":bool(row["complete"])}
            anchors={}
            for row in db.execute(
                f"SELECT session_id,evidence_id,generation_id,track_id,anchor_offset_ms,iou,provenance FROM tracking_anchors WHERE session_id IN ({placeholders})",unique):
                anchors.setdefault(row["session_id"],{})[row["evidence_id"]]={
                    "generation_id":row["generation_id"],"track_id":row["track_id"],
                    "anchor_offset_ms":int(row["anchor_offset_ms"]),"iou":float(row["iou"]),
                    "provenance":row["provenance"]}
            for session_id,row in sessions.items():
                version=int(row["version"])
                result[session_id]={"as_of_version":version,
                    "as_of_ms":self._snapshot_watermark(db,session_id,version),
                    "tracking_generations":tracking.get(session_id,{}),
                    "tracking_anchors":anchors.get(session_id,{})}
        return result

    def create_tracking_backfill_map(self, session_id, generation_id, evidence_ids, *,
                                     legacy_recheck=False,tolerance_ms=200,minimum_iou=.75):
        """Link legacy caption evidence only when one clean bbox anchor is unique."""
        generation_id=str(generation_id)
        with self.connect() as db:
            db.execute("BEGIN")
            session=db.execute("SELECT status FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not session:
                raise LiveNotFound
            generation=db.execute("SELECT kind,complete FROM tracking_generations WHERE session_id=? AND generation_id=?",
                                  (session_id,generation_id)).fetchone()
            if session["status"] not in ("stopped","stopped_partial") or not generation or generation["kind"]!="backfill" or not generation["complete"]:
                raise LiveConflict("backfill mapping requires a completed revision on a stopped session")
            batches=[dict(row) for row in db.execute("SELECT through_ms,samples_zlib FROM tracking_batches WHERE session_id=? AND generation_id=? ORDER BY version",
                                                    (session_id,generation_id))]
            targets={row["evidence_id"]:dict(row) for row in db.execute(
                f"SELECT evidence_id,track_id,offset_ms,bbox,overlap_detected FROM observations WHERE session_id=? AND evidence_id IN ({','.join('?' for _ in evidence_ids)})",
                (session_id,*evidence_ids))} if evidence_ids else {}
            existing={row["evidence_id"]:dict(row) for row in db.execute(
                f"SELECT evidence_id,generation_id,track_id,anchor_offset_ms,iou,provenance FROM tracking_anchors WHERE session_id=? AND evidence_id IN ({','.join('?' for _ in evidence_ids)})",
                (session_id,*evidence_ids))} if evidence_ids else {}
        candidates=[]
        for batch in batches:
            for offset,raw_id,x1,y1,x2,y2 in json.loads(zlib.decompress(batch["samples_zlib"])):
                candidates.append((int(offset),int(raw_id),[int(x1)/65535,int(y1)/65535,int(x2)/65535,int(y2)/65535]))
        mapped=[]; unmapped=[]
        for evidence_id in dict.fromkeys(map(str,evidence_ids)):
            target=targets.get(evidence_id)
            if not target:
                unmapped.append({"evidence_id":evidence_id,"reason":"evidence_missing"}); continue
            prior=existing.get(evidence_id)
            if prior:
                if prior["generation_id"]==generation_id:
                    mapped.append({"evidence_id":evidence_id,"source_track_id":target["track_id"],
                        "track_id":prior["track_id"],"anchor_offset_ms":prior["anchor_offset_ms"],
                        "iou":prior["iou"],"provenance":prior["provenance"],"duplicate":True})
                else:
                    unmapped.append({"evidence_id":evidence_id,"reason":"already_mapped_to_other_revision"})
                continue
            if target["overlap_detected"] and not legacy_recheck:
                unmapped.append({"evidence_id":evidence_id,"reason":"overlap_ambiguous"}); continue
            try:
                box=json.loads(target["bbox"]) if target["bbox"] else None
                if not box or len(box)!=4 or any(not 0<=float(value)<=1 for value in box):
                    raise ValueError
                tx1,ty1,tx2,ty2=map(float,box)
                if tx2<=tx1 or ty2<=ty1:
                    raise ValueError
            except (ValueError,TypeError):
                unmapped.append({"evidence_id":evidence_id,"reason":"bbox_unavailable"}); continue
            by_track={}
            for offset,raw_id,box2 in candidates:
                if abs(offset-int(target["offset_ms"]))>tolerance_ms:
                    continue
                x1,y1,x2,y2=box2
                intersection=max(0,min(tx2,x2)-max(tx1,x1))*max(0,min(ty2,y2)-max(ty1,y1))
                union=(tx2-tx1)*(ty2-ty1)+(x2-x1)*(y2-y1)-intersection
                iou=intersection/union if union>0 else 0
                if iou>=minimum_iou:
                    track_id=f"{session_id}:g{generation_id}:{raw_id}"
                    row=(iou,-abs(offset-int(target["offset_ms"])),offset,track_id,box2,raw_id)
                    if track_id not in by_track or row>by_track[track_id]:
                        by_track[track_id]=row
            if len(by_track)!=1:
                unmapped.append({"evidence_id":evidence_id,
                                 "reason":"no_bbox_anchor" if not by_track else "ambiguous_bbox_anchor"})
                continue
            iou,_distance,offset,track_id,matched_box,matched_raw=next(iter(by_track.values()))
            other_overlap=False
            for candidate_offset,candidate_raw,candidate_box in candidates:
                if candidate_offset!=offset or candidate_raw==matched_raw:
                    continue
                if (min(matched_box[2],candidate_box[2])>max(matched_box[0],candidate_box[0]) and
                    min(matched_box[3],candidate_box[3])>max(matched_box[1],candidate_box[1])):
                    other_overlap=True
                    break
            if other_overlap:
                unmapped.append({"evidence_id":evidence_id,"reason":"backfill_anchor_overlapping"}); continue
            with self.lock,self.connect() as db:
                try:
                    provenance="legacy_overlap_unknown_rechecked" if target["overlap_detected"] else "unique_bbox_anchor"
                    db.execute("INSERT INTO tracking_anchors(session_id,evidence_id,generation_id,track_id,anchor_offset_ms,iou,provenance) VALUES(?,?,?,?,?,?,?)",
                               (session_id,evidence_id,generation_id,track_id,offset,iou,provenance))
                except sqlite3.IntegrityError:
                    unmapped.append({"evidence_id":evidence_id,"reason":"anchor_race"}); continue
            mapped.append({"evidence_id":evidence_id,"source_track_id":target["track_id"],
                           "track_id":track_id,"anchor_offset_ms":offset,"iou":round(iou,6),
                           "provenance":provenance,"duplicate":False})
        return {"generation_id":generation_id,"mapped":mapped,"unmapped":unmapped}

    def begin_stop(self, session_id):
        with self.connect() as db:
            row=db.execute("SELECT status FROM sessions WHERE session_id=?",(session_id,)).fetchone()
            if not row:
                raise LiveNotFound
            if row["status"] == "recording":
                db.execute("UPDATE sessions SET status='finalizing' WHERE session_id=?",(session_id,))
        return self.get(session_id)

    def stop(self, session_id, partial=False):
        with self.connect() as db:
            cur=db.execute("UPDATE sessions SET status=?,stopped_at=datetime('now') WHERE session_id=? AND status IN ('recording','finalizing')",("stopped_partial" if partial else "stopped",session_id))
            if cur.rowcount == 0 and not db.execute("SELECT 1 FROM sessions WHERE session_id=?",(session_id,)).fetchone():
                raise LiveNotFound
        return self.get(session_id)

    def delete(self, session_id):
        with self.lock:
            with self.connect() as db:
                row=db.execute("SELECT status FROM sessions WHERE session_id=?",(session_id,)).fetchone()
                if not row:
                    import shutil
                    shutil.rmtree(self.media/session_id,ignore_errors=True)
                    return
                if row["status"] in ("recording","finalizing"):
                    raise LiveConflict("stop session before deleting")
                db.execute("UPDATE sessions SET status='deleting' WHERE session_id=?",(session_id,))
            import shutil
            shutil.rmtree(self.media / session_id, ignore_errors=True)
            with self.connect() as db:
                evidence=[row[0] for row in db.execute("SELECT evidence_id FROM observations WHERE session_id=?",(session_id,))]
                for table in ("pilot_bm25_whole_v4","pilot_bm25_chunk_v4"):
                    try:
                        marks=','.join('?' for _ in evidence)
                        keys=[row[0] for row in db.execute(f"SELECT id FROM {table} WHERE evidence_id IN ({marks})",evidence)] if evidence else []
                        if evidence:
                            db.execute(f"DELETE FROM {table} WHERE evidence_id IN ({marks})",evidence)
                        if keys:
                            key_marks=','.join('?' for _ in keys)
                            db.execute(f"DELETE FROM pilot_bm25_keys WHERE id IN ({key_marks})",keys)
                    except sqlite3.OperationalError:
                        pass
                db.execute("DELETE FROM sessions WHERE session_id=?",(session_id,))

    @staticmethod
    def _fsync_dir(directory):
        try:
            fd=os.open(directory,os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass
