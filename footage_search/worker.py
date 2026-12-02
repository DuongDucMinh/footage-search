from __future__ import annotations

import base64
from collections import defaultdict
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import monotonic
from uuid import uuid4

from filelock import FileLock, Timeout
from imageio_ffmpeg import get_ffmpeg_exe

from footage_search.captions import STYLES, TEXT_STYLES, decode_caption, format_facts
from footage_search.models import ModelError
from footage_search.retrieval import prepare_index
from footage_search.tracing import Trace
from footage_search.visuals import TRACK_GAP_MS, write_preview


logger = logging.getLogger(__name__)
FPS = 24


def run_worker(store, model, stopped):
    lock = FileLock(store.root / "worker.lock")
    try:
        lock.acquire(timeout=0)
    except Timeout:
        logger.warning("Một worker khác đang xử lý kho này.")
        return
    try:
        store.recover()
        while not stopped.is_set():
            job = store.claim()
            if job is None:
                stopped.wait(0.4)
                continue
            try:
                process(store, model, job, stopped)
            except Exception as exc:
                logger.exception("Lần xử lý %s thất bại", job["run_id"])
                message = str(exc) if isinstance(exc, (ValueError, ModelError)) else "Không xử lý được clip. Xem log local rồi thử lại."
                store.fail(job["run_id"], message)
    finally:
        lock.release()


def detector_device():
    configured = os.environ.get("FOOTAGE_DEVICE")
    if configured:
        return configured
    if sys.platform == "darwin":
        from torch.backends import mps

        if mps.is_available():
            return "mps"
    return "cpu"


def start_worker(store, model):
    stopped = threading.Event()
    thread = threading.Thread(target=run_worker, args=(store, model, stopped), daemon=True)
    thread.start()
    return stopped, thread


def normalize(source, output):
    command = [
        get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(source),
        "-map", "0:v:0", "-map", "0:a:0?", "-vf", f"fps={FPS}",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-movflags", "+faststart", str(output),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Quá thời gian chuẩn hóa video.") from exc
    if completed.returncode:
        logger.info("FFmpeg: %s", completed.stderr.strip())
        raise ValueError("Không đọc được video. Kiểm tra định dạng và tệp nguồn.")


def process(store, model, job, stopped):
    trace = Trace("ingest", run_id=job["run_id"], clip_id=job["clip_id"])
    try:
        with trace.activate():
            _process(store, model, job, stopped, trace)
    except Exception as exc:
        trace.write(store.root, exc)
        raise
    trace.write(store.root)


def _process(store, model, job, stopped, trace):
    run_id = job["run_id"]
    destination = store.root / "runs" / run_id
    destination.mkdir(parents=True, exist_ok=True)
    video = destination / "video.mp4"
    started = monotonic()
    store.update_progress(run_id, "normalize")
    with trace.measure("transcode"):
        normalize(store.root / job["source"], video)
    transcoded = monotonic()
    try:
        import cv2
        from ultralytics import YOLO
    except ImportError as exc:
        raise ValueError("Thiếu gói detector. Cài footage-search[vision] rồi thử lại.") from exc

    weights = os.environ.get("FOOTAGE_DETECTOR", "models/yolo11n.pt")
    if not Path(weights).is_file():
        raise ValueError(f"Thiếu weights detector tại {weights}. Kiểm tra hướng dẫn README.")
    detector = YOLO(weights)
    device = detector_device()
    interval_ms = round(1000 * float(os.environ.get("FOOTAGE_CAPTION_INTERVAL", "6")))
    if interval_ms < 1:
        raise ValueError("FOOTAGE_CAPTION_INTERVAL cần lớn hơn 0.")
    caption_style = os.environ.get("FOOTAGE_CAPTION_STYLE", "free_target")
    if caption_style not in STYLES:
        raise ValueError(f"FOOTAGE_CAPTION_STYLE cần là một trong: {', '.join(STYLES)}.")
    preindex = os.environ.get("FOOTAGE_SEARCH_METHOD", "bm25")
    trace.data["settings"].update(vlm=model.model, caption_style=caption_style, preindex=preindex)
    trace.data["counts"]["caption_format_errors"] = 0

    capture = cv2.VideoCapture(str(video))
    total_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
    analysis_percent = 0 if total_frames > 0 else None
    last_report = monotonic()
    store.update_progress(run_id, "analyze", analysis_percent)
    frame_index = 0
    last_caption = {}
    tracks = defaultdict(list)
    active_tracks = {}
    observations = []
    detection_seconds = description_seconds = 0.0
    try:
        while not stopped.is_set():
            if analysis_percent is not None and monotonic() - last_report >= 1:
                percent = min(99, int(100 * frame_index / total_frames))
                if percent > analysis_percent:
                    store.update_progress(run_id, "analyze", percent)
                    analysis_percent = percent
                last_report = monotonic()
            success, frame = capture.read()
            if not success:
                break
            offset_ms = round(frame_index * 1000 / FPS)
            frame_index += 1
            if (frame_index - 1) % 4:
                continue

            start = monotonic()
            result = detector.track(frame, persist=True, tracker="bytetrack.yaml", classes=[0],
                                    device=device, verbose=False)[0]
            detection_seconds += monotonic() - start
            if result.boxes.id is None:
                continue

            track_ids = result.boxes.id.int().cpu().tolist()
            boxes = result.boxes.xyxy.int().cpu().tolist()
            height, width = frame.shape[:2]
            for tracker_id, (left, top, right, bottom) in zip(track_ids, boxes):
                left, top = max(left, 0), max(top, 0)
                right, bottom = min(right, width), min(bottom, height)
                if right <= left or bottom <= top:
                    continue
                track_id = active_tracks.get(tracker_id, str(tracker_id))
                if tracks[track_id] and offset_ms - tracks[track_id][-1][0] > TRACK_GAP_MS:
                    track_id = f"{tracker_id}:{offset_ms}"
                active_tracks[tracker_id] = track_id
                tracks[track_id].append([
                    offset_ms, *(round(value, 5) for value in
                                 (left / width, top / height, right / width, bottom / height)),
                ])
                if track_id in last_caption and offset_ms - last_caption[track_id] < interval_ms:
                    continue
                crop = frame[top:bottom, left:right]
                crop_height, crop_width = crop.shape[:2]
                if max(crop_height, crop_width) > 560:
                    scale = 560 / max(crop_height, crop_width)
                    crop = cv2.resize(crop, (max(1, round(crop_width * scale)),
                                             max(1, round(crop_height * scale))))
                encoded_ok, image = cv2.imencode(".jpg", crop)
                if not encoded_ok:
                    continue
                image_bytes = image.tobytes()
                image = base64.b64encode(image_bytes).decode()
                start = monotonic()
                with trace.measure("caption"):
                    raw = model.caption(image) if caption_style == "free" else model.caption_variant(image, caption_style)
                description_seconds += monotonic() - start
                with trace.measure("parse_chunk"):
                    facts, parsed = decode_caption(raw, caption_style)
                    if not parsed:
                        trace.data["counts"]["caption_format_errors"] += 1
                    caption = raw if caption_style in TEXT_STYLES else format_facts(facts)
                evidence_id = uuid4().hex
                (destination / f"{evidence_id}.jpg").write_bytes(image_bytes)
                write_preview(frame, (left, top, right, bottom),
                              destination / f"{evidence_id}.preview.jpg", cv2)
                observations.append({"evidence_id": evidence_id, "track_id": track_id,
                                     "offset_ms": offset_ms, "caption": caption, "caption_raw": raw,
                                     "caption_style": caption_style, "facts": facts})
                last_caption[track_id] = offset_ms
    finally:
        capture.release()
    if stopped.is_set():
        raise ValueError("Lần xử lý bị dừng. Hãy thử lại.")
    if not frame_index:
        raise ValueError("Video không có frame đọc được.")
    trace.data["stages_ms"]["detection_tracking"] = round(detection_seconds * 1000, 3)
    trace.data["counts"].update(observations=len(observations), frames=frame_index)
    store.update_progress(run_id, "index")
    with trace.measure("prepare_indexes"):
        prepare_index(store, observations, preindex, trace)
    stats = {"normalize_s": round(transcoded - started, 2), "tracking_s": round(detection_seconds, 2),
             "vlm_s": round(description_seconds, 2), "total_s": round(monotonic() - started, 2),
             "observations": len(observations), "caption_format_errors": trace.data["counts"]["caption_format_errors"]}
    config = {"detector": weights, "device": device, "vlm": model.model, "tracking_fps": FPS / 4,
              "caption_interval_ms": interval_ms, "caption_style": caption_style}
    (destination / "tracks.json").write_text(json.dumps(tracks, separators=(",", ":")))
    with trace.measure("publish"):
        store.publish(run_id, job["clip_id"], round(frame_index * 1000 / FPS), "full",
                      json.dumps(stats), json.dumps(config), observations)
    logger.info("Clip %s sẵn sàng: %s", job["clip_id"], stats)
