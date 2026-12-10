"""Build bounded, immutable, seekable MP4 snapshots from committed live segments."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
from time import time
from uuid import uuid4

from filelock import FileLock, Timeout
from imageio_ffmpeg import get_ffmpeg_exe

from .store import LiveCapacityError, LiveNotFound


class PlaybackError(RuntimeError):
    pass


class PlaybackConflict(PlaybackError):
    pass


@dataclass(frozen=True)
class PlaybackSnapshot:
    path: Path
    through_ms: int
    version: str
    size: int
    lease_path: Path | None = None

    def release(self):
        if self.lease_path is not None:
            self.lease_path.unlink(missing_ok=True)


class PlaybackMaterializer:
    """Cache one concat-copy MP4 per immutable committed prefix.

    Original segment files are never changed or removed. Derived snapshots live
    below that session's media directory, so explicit session deletion owns
    their lifecycle as well.
    """

    max_versions = 32
    max_cache_bytes = 2_000_000_000

    def __init__(self, store, *, ffmpeg=None, cache_ttl_seconds=120):
        self.store = store
        self.ffmpeg = ffmpeg or get_ffmpeg_exe()
        self.cache_ttl_seconds=float(cache_ttl_seconds)
        self._locks_guard = threading.Lock()
        self._locks: dict[str, threading.RLock] = {}

    def _session_lock(self, session_id):
        with self._locks_guard:
            return self._locks.setdefault(session_id, threading.RLock())

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    def _prefix(self, session_id: str, through_ms: int | None):
        try:
            rows = self.store.timeline(session_id)
        except LiveNotFound:
            raise
        if not rows:
            raise PlaybackError("No closed video segments are available yet.")
        expected_start = 0
        prefix = []
        for expected_seq, row in enumerate(rows):
            if row["seq"] != expected_seq or row["start_ms"] != expected_start:
                raise PlaybackError("Committed live video timeline is incomplete.")
            if row["end_ms"] <= row["start_ms"]:
                raise PlaybackError("Committed live video segment has an invalid duration.")
            expected_start = int(row["end_ms"])
            prefix.append(row)
            if through_ms is not None and expected_start == through_ms:
                break
            if through_ms is not None and expected_start > through_ms:
                raise PlaybackConflict("through_ms must match a closed segment boundary.")
        if through_ms is not None and (not prefix or prefix[-1]["end_ms"] != through_ms):
            raise PlaybackConflict("through_ms is beyond the committed video timeline.")
        return prefix, int(prefix[-1]["end_ms"])

    def _validate_segments(self, session_id, rows):
        directory = (self.store.media / session_id).resolve()
        validated = []
        for expected_seq, row in enumerate(rows):
            expected_name = f"segment-{expected_seq:06d}.mp4"
            if row["seq"] != expected_seq or row["path"] != expected_name:
                raise PlaybackError("Committed segment manifest has an unexpected file identity.")
            path = (directory / row["path"]).resolve()
            if path.parent != directory or not path.is_file():
                raise PlaybackError(f"Committed video segment {expected_seq} is missing.")
            size = path.stat().st_size
            if size <= 0 or size != int(row["size"]):
                raise PlaybackError(f"Committed video segment {expected_seq} has an invalid size.")
            digest = self._sha256(path)
            if digest != row["digest"]:
                raise PlaybackError(f"Committed video segment {expected_seq} failed its checksum.")
            validated.append({**row, "path_obj": path, "actual_digest": digest})
        return directory, validated

    def _fingerprint(self, session_id, through_ms, rows):
        material = {
            "session_id": session_id,
            "through_ms": through_ms,
            "segments": [{key: row[key] for key in ("seq", "start_ms", "end_ms", "size", "digest")}
                         for row in rows],
        }
        return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    @staticmethod
    def _make_lease(cache_dir, version):
        lease = cache_dir / f".lease-{version}-{uuid4().hex}"
        try:
            lease.write_text(f"{os.getpid()} {time()}\n", encoding="ascii")
        except OSError as exc:
            raise LiveCapacityError("Could not reserve playback response lease; retry after storage recovers.") from exc
        return lease

    def _has_live_lease(self, cache_dir, version, now):
        for lease in cache_dir.glob(f".lease-{version}-*"):
            try:
                if now - lease.stat().st_mtime <= 24 * 60 * 60:
                    return True
                lease.unlink(missing_ok=True)
            except OSError:
                # A lease we cannot inspect must protect the cached response.
                return True
        return False

    def _evict_inactive(self, cache_dir, *, keep_version):
        now=time()
        for path in cache_dir.glob("*.mp4"):
            if path.stem == keep_version:
                continue
            try:
                if now - path.stat().st_mtime <= self.cache_ttl_seconds:
                    continue
                if not self._has_live_lease(cache_dir, path.stem, now):
                    path.unlink(missing_ok=True)
            except OSError:
                continue

    def prepare(self, session_id: str, through_ms: int | None = None, *, lease=False) -> PlaybackSnapshot:
        rows, through_ms = self._prefix(session_id, through_ms)
        version = self._fingerprint(session_id, through_ms, rows)
        directory = (self.store.media / session_id).resolve()
        cache_dir = directory / "playback-cache"
        cache_path = cache_dir / f"{version}.mp4"
        lock_path = cache_dir / ".session.lock"
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise LiveCapacityError("Could not create the temporary live playback cache.") from exc

        # In-process and cross-process exclusion prevents duplicate whole-session
        # materializations for repeated native-player Range requests.
        with self._session_lock(session_id):
            try:
                with FileLock(str(lock_path), timeout=120):
                    self._evict_inactive(cache_dir, keep_version=version)
                    if cache_path.is_file() and cache_path.stat().st_size > 0:
                        os.utime(cache_path, None)
                        lease_path=self._make_lease(cache_dir,version) if lease else None
                        return PlaybackSnapshot(cache_path, through_ms, version,
                                                cache_path.stat().st_size,lease_path)
                    directory, rows = self._validate_segments(session_id, rows)
                    existing = list(cache_dir.glob("*.mp4"))
                    existing_bytes = sum(path.stat().st_size for path in existing if path.is_file())
                    estimate = sum(int(row["size"]) for row in rows) + 1_000_000
                    if len(existing) >= self.max_versions or existing_bytes + estimate > self.max_cache_bytes:
                        raise LiveCapacityError("Live playback cache is full of recent snapshots; retry after inactive snapshots expire.")
                    self.store.ensure_capacity(estimate)
                    self._build(directory, cache_dir, cache_path, rows)
                    size = cache_path.stat().st_size
                    if size <= 0:
                        cache_path.unlink(missing_ok=True)
                        raise PlaybackError("FFmpeg produced an empty playback snapshot.")
                    if size + existing_bytes > self.max_cache_bytes:
                        cache_path.unlink(missing_ok=True)
                        raise LiveCapacityError("Live playback snapshot exceeded its cache budget.")
                    try:
                        self.store.ensure_capacity(0)
                    except LiveCapacityError:
                        cache_path.unlink(missing_ok=True)
                        raise
                    lease_path=self._make_lease(cache_dir,version) if lease else None
                    return PlaybackSnapshot(cache_path, through_ms, version, size,lease_path)
            except Timeout as exc:
                raise LiveCapacityError("Another playback snapshot is still being prepared.") from exc

    def _build(self, directory, cache_dir, cache_path, rows):
        list_path = directory / f".playback-concat-{cache_path.stem}.txt"
        temp_path = cache_dir / f"{cache_path.stem}.tmp.mp4"
        try:
            list_path.write_text("".join(f"file '{row['path_obj'].name}'\n" for row in rows), encoding="utf-8")
            command = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                       "-f", "concat", "-safe", "1", "-i", str(list_path.relative_to(directory)),
                       "-map", "0:v:0", "-an", "-c:v", "copy", "-movflags", "+faststart",
                       str(temp_path.relative_to(directory))]
            result = subprocess.run(command, cwd=directory, capture_output=True, text=True,
                                    timeout=300, check=False)
            if result.returncode:
                raise PlaybackError(result.stderr.strip()[-1000:] or "Could not concatenate committed MP4 segments.")
            if not temp_path.is_file() or temp_path.stat().st_size == 0:
                raise PlaybackError("FFmpeg did not create a playback snapshot.")
            os.replace(temp_path, cache_path)
        except subprocess.TimeoutExpired as exc:
            raise PlaybackError("Playback snapshot preparation timed out.") from exc
        except OSError as exc:
            raise PlaybackError(f"Playback snapshot storage failed: {exc}") from exc
        finally:
            list_path.unlink(missing_ok=True)
            temp_path.unlink(missing_ok=True)
