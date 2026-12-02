import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from imageio_ffmpeg import get_ffmpeg_exe


TRACK_GAP_MS = 500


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


def playback_track(directory: Path, track_id: str, offset_ms: int):
    path = directory / "tracks.json"
    if not path.is_file():
        return []
    samples = json.loads(path.read_text()).get(track_id, [])
    for interval in track_intervals(samples):
        start, end = interval["start_ms"], interval["end_ms"]
        if start <= offset_ms <= end:
            return [sample for sample in samples if start <= sample[0] <= end]
    return []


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
