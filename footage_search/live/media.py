"""Incremental live media ingestion.

MediaRecorder's later WebM blobs are continuation data, not independent videos.
This module feeds them, in sequence, to one long-lived FFmpeg demuxer and lets
the segment muxer close independently playable MP4 files as keyframes arrive.
"""
from __future__ import annotations

import csv
import hashlib
import os
from pathlib import Path
import subprocess
from threading import RLock
from time import monotonic, sleep

from imageio_ffmpeg import get_ffmpeg_exe


class MediaError(RuntimeError):
    pass


class PersistentSegmenter:
    """Consume ordered WebM bytes and expose only FFmpeg-closed MP4 segments."""

    output_fps = 15

    def __init__(self, root: Path, *, segment_seconds: float = 2.0):
        if segment_seconds <= 0:
            raise ValueError("segment_seconds must be positive")
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.segment_seconds = segment_seconds
        self.list_path = self.root / "segments.csv"
        self.lock = RLock()
        self.next_seq = 0
        self.hashes: dict[int, str] = {}
        self.process: subprocess.Popen | None = None
        self.error: str | None = None

    def _start(self):
        if self.process is not None:
            return
        pattern = self.root / "segment-%06d.mp4"
        command = [
            get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin",
            "-probesize", "32", "-analyzeduration", "0", "-fflags", "+genpts",
            "-i", "pipe:0", "-map", "0:v:0",
            # Chrome MediaRecorder WebM often has a 1/1000 timebase and FFmpeg
            # reports r_frame_rate=1000 even when the actual stream is 15fps.
            # Normalize output to the supported 15fps capture cadence; leaving
            # FFmpeg in auto mode duplicates those packets to 1kfps.
            "-fps_mode", "cfr", "-r", str(self.output_fps),
            "-enc_time_base:v", f"1/{self.output_fps}",
            # Keep source dimensions up to 1280x720 without enlarging smaller inputs.
            "-vf", "scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26",
            "-maxrate", "5000k", "-bufsize", "10000k", "-pix_fmt",
            "yuv420p", "-g", "60", "-keyint_min", "1", "-sc_threshold", "0",
            "-force_key_frames", f"expr:gte(t,n_forced*{self.segment_seconds})",
            "-f", "segment", "-segment_time", str(self.segment_seconds),
            "-reset_timestamps", "1", "-segment_format", "mp4",
            "-segment_format_options", "movflags=+faststart", "-segment_list",
            str(self.list_path), "-segment_list_type", "csv", str(pattern),
        ]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        bufsize=0)

    def append(self, seq: int, data: bytes, *, digest: str | None = None) -> dict:
        """Append a single recorder continuation chunk, idempotently by sequence."""
        if not data:
            raise ValueError("empty media chunk")
        actual = hashlib.sha256(data).hexdigest()
        if digest is not None and actual != digest.lower():
            raise ValueError("chunk checksum mismatch")
        with self.lock:
            previous = self.hashes.get(seq)
            if previous is not None:
                if previous != actual:
                    raise MediaError("sequence was already committed with different bytes")
                return {"seq": seq, "duplicate": True, "segments": self.segments()}
            if seq != self.next_seq:
                raise MediaError(f"expected chunk sequence {self.next_seq}")
            self._start()
            assert self.process and self.process.stdin
            try:
                self.process.stdin.write(data)
                self.process.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                self.error = self._stderr()
                raise MediaError(self.error or "media decoder stopped") from exc
            self.hashes[seq] = actual
            self.next_seq += 1
            return {"seq": seq, "duplicate": False, "segments": self.segments()}

    def _stderr(self) -> str:
        # stderr is intentionally DEVNULL: reading a PIPE before process exit can block
        # the capture request indefinitely if FFmpeg is still alive.
        return ""

    def manifest(self) -> list[dict]:
        """Return closed rows from FFmpeg's list, including locally acked files removed from spool."""
        rows = []
        if not self.list_path.is_file():
            return rows
        with self.lock, self.list_path.open(newline="", encoding="utf-8") as stream:
            for row in csv.reader(stream):
                if len(row) != 3:
                    continue
                name, start, end = row
                try:
                    start_ms, end_ms = round(float(start) * 1000), round(float(end) * 1000)
                except ValueError:
                    continue
                path = self.root / name
                try:
                    seq=int(Path(name).stem.split("-")[-1])
                except ValueError:
                    continue
                rows.append({"seq":seq,"path":path,"start_ms":start_ms,
                             "end_ms":end_ms,"size":path.stat().st_size if path.is_file() else 0,
                             "available":path.is_file() and path.stat().st_size>0})
        return rows

    def segments(self) -> list[dict]:
        """Return only closed playable files currently held in the local spool."""
        return [row for row in self.manifest() if row["available"]]

    def finish(self, timeout: float = 15.0) -> list[dict]:
        """Close stdin, wait for FFmpeg to flush final segment, then return manifest."""
        with self.lock:
            if self.process is None:
                return []
            process = self.process
            if process.stdin and not process.stdin.closed:
                process.stdin.close()
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            process.kill()
            process.wait(timeout=2)
            raise MediaError("timed out finalizing live media") from exc
        if process.returncode:
            self.error = self._stderr()
            raise MediaError(self.error or "could not finalize live media")
        return self.segments()

    def abort(self):
        with self.lock:
            process = self.process
            if process and process.poll() is None:
                process.kill()
                process.wait(timeout=2)
