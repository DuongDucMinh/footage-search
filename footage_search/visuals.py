import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from imageio_ffmpeg import get_ffmpeg_exe


TRACK_GAP_MS = 500


def boxes_overlap(target, other):
    """Return whether two (left, top, right, bottom) detection boxes intersect."""
    left = max(float(target[0]), float(other[0]))
    top = max(float(target[1]), float(other[1]))
    right = min(float(target[2]), float(other[2]))
    bottom = min(float(target[3]), float(other[3]))
    return right > left and bottom > top


def has_other_person_overlap(target, boxes):
    """Flag any other detected person box intersecting the target box."""
    return any(boxes_overlap(target, other) for other in boxes)


def snapshot(source: Path, output: Path, offset_ms: int):
    if output.is_file():
        return True
    if not source.is_file():
        return False
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        candidate = Path(temp) / "frame.jpg"
        try:
            result = subprocess.run(
                [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                 "-ss", f"{offset_ms / 1000:.3f}", "-i", str(source), "-map", "0:v:0",
                 "-frames:v", "1", "-vf",
                 "scale='min(960,iw)':'min(960,ih)':force_original_aspect_ratio=decrease",
                 "-q:v", "3", "-update", "1", str(candidate)],
                capture_output=True, timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        if result.returncode or not candidate.is_file() or not candidate.stat().st_size:
            return False
        # Publish atomically so concurrent image requests never serve a partial JPEG.
        candidate.replace(output)
        return True


def _load_tracks(directory: Path):
    try:
        tracks = json.loads((directory / "tracks.json").read_text())
    except (OSError, ValueError):
        return {}
    return tracks if isinstance(tracks, dict) else {}


def _valid_samples(samples):
    if not isinstance(samples, list):
        return
    for sample in samples:
        if not (isinstance(sample, list) and len(sample) == 5 and
                all(type(value) in (float, int) for value in sample)):
            continue
        offset, left, top, right, bottom = sample
        if (0 <= offset < 2**53 and int(offset) == offset
                and 0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            yield [int(offset), left, top, right, bottom]


def playback_track(directory: Path, track_id: str, offset_ms: int):
    """Return this track's complete, ordered samples for gap-aware playback.

    Intervals are a presentation concern: callers split these samples at
    TRACK_GAP_MS and must never connect boxes across those boundaries.
    ``offset_ms`` remains in the signature for compatibility with callers that
    select a track from an evidence timestamp.
    """
    samples = _load_tracks(directory).get(track_id, [])
    # Stable deduplication prevents a duplicate PTS from creating a zero-width
    # interpolation interval in the browser.
    by_offset = {row[0]: row for row in _valid_samples(samples)}
    return [by_offset[offset] for offset in sorted(by_offset)]


def track_frame_qualities(directory: Path):
    """Compute image-quality signals once for each detection in a run."""
    frames = {}
    for other_id, samples in _load_tracks(directory).items():
        for sample in _valid_samples(samples):
            frames.setdefault(sample[0], []).append((other_id, sample[1:5]))
    qualities = {}
    for offset_ms, detections in frames.items():
        for track_id, target in detections:
            left, top, right, bottom = target
            width, height = right - left, bottom - top
            area = width * height
            if area <= 0:
                continue
            max_overlap = 0.0
            for other_id, other in detections:
                if other_id == track_id:
                    continue
                x1, y1 = max(left, other[0]), max(top, other[1])
                x2, y2 = min(right, other[2]), min(bottom, other[3])
                intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
                max_overlap = max(max_overlap, intersection / area)
            # Any bbox intersection may signal mixed-person crop content;
            # geometry alone cannot establish ownership of the shared region.
            overlap_ambiguous = max_overlap >= 0.50
            edge_margin = min(left, top, 1 - right, 1 - bottom)
            completeness = 0.25 if edge_margin <= 0.015 else 1.0
            scale = min(1.0, height / 0.50)
            quality = 0.0 if overlap_ambiguous else scale * completeness * (1 - max_overlap)
            key = (track_id, offset_ms)
            # A conflicting duplicate cannot establish an unambiguous location.
            point = [(left + right) / 2, bottom]
            if key in qualities and qualities[key]["point"] != point:
                point = None
            qualities[key] = {
                "point": point,
                "overlap_ambiguous": overlap_ambiguous, "quality": quality,
                "overlap_ratio": max_overlap,
            }
    return qualities


def track_intervals(samples):
    intervals = []
    for offset, *_ in samples:
        if not intervals or offset - intervals[-1]["end_ms"] > TRACK_GAP_MS:
            intervals.append({"start_ms": offset, "end_ms": offset})
        else:
            intervals[-1]["end_ms"] = offset
    return intervals


def write_preview(frame, box, output, cv2):
    height, width = frame.shape[:2]
    left, top, right, bottom = box
    # Include context on all sides without cutting off the tracked person's bounds.
    crop_height = min(height, max((bottom - top) * 1.55, (right - left) * 1.55, 180))
    crop_width = min(width, max(crop_height * 1.55, (right - left) * 1.55))
    x = round(max(0, min(width - crop_width, (left + right - crop_width) / 2)))
    y = round(max(0, min(height - crop_height, (top + bottom - crop_height) / 2)))
    crop = frame[y:y + round(crop_height), x:x + round(crop_width)].copy()
    ratio = 1
    if max(crop.shape[:2]) > 960:
        ratio = 960 / max(crop.shape[:2])
        crop = cv2.resize(crop, None, fx=ratio, fy=ratio, interpolation=cv2.INTER_AREA)
    start = (round((left - x) * ratio), round((top - y) * ratio))
    end = (round((right - x) * ratio) - 1, round((bottom - y) * ratio) - 1)
    thickness = max(1, round(max(crop.shape[:2]) / 260))
    cv2.rectangle(crop, start, end, (32, 51, 43), thickness + 2, lineType=cv2.LINE_AA)
    cv2.rectangle(crop, start, end, (172, 245, 113), thickness, lineType=cv2.LINE_AA)
    cv2.imwrite(str(output), crop, [cv2.IMWRITE_JPEG_QUALITY, 94])
