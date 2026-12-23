import json
from pathlib import Path
import subprocess

from imageio_ffmpeg import get_ffmpeg_exe

from footage_search.storage import Store


FULL = "áo sọc, mũ trắng, túi giấy"


class FixtureEngine:
    def parse(self, query):
        return [(text, text) for text in map(str.strip, query.split(","))]

    def evaluate(self, criteria, rows):
        return {
            row["evidence_id"]: [
                {"label": text, "status": json.loads(row["caption"]).get(text, "unknown"), "reason": None}
                for text, _ in criteria
            ]
            for row in rows
        }


def seed(store, create_media=False):
    sources = [
        ("first", "G639", "2018-05-16T14:25:00-04:00", [
            ("shared", "a", 1100, ["match", "match", "match"]),
            ("split", "d1", 2100, ["match", "mismatch", "unknown"]),
            ("split", "d2", 3200, ["unknown", "unknown", "match"]),
        ]),
        ("second", "G336", "2018-05-16T14:25:00-04:00", [
            ("shared", "b", 1300, ["match", "match", "unknown"]),
            ("alt", "c", 1800, ["mismatch", "match", "match"]),
        ]),
        ("no-clock", "G777", None, []),
    ]
    run_ids = {}
    for clip_id, camera, recorded_at, fixture in sources:
        store.add(clip_id, "school", camera, clip_id + ".mp4", recorded_at, "original")
        job = store.claim()
        run = job["run_id"]
        run_ids[clip_id] = run
        if create_media:
            path = store.root / "runs" / run
            path.mkdir(parents=True)
            color = "green" if camera == "G639" else "navy"
            encode_fixture(path / "video.mp4", color)
            if clip_id == "first":
                # Queued uploads use the original file to generate their poster.
                (store.root / "original").write_bytes((path / "video.mp4").read_bytes())
            for _, evidence, _, _ in fixture:
                subprocess.run(
                    [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i",
                     str(path / "video.mp4"), "-frames:v", "1", str(path / (evidence + ".jpg"))],
                    check=True,
                )
        observations = [
            {"track_id": track, "evidence_id": evidence, "offset_ms": offset,
             "caption": json.dumps(dict(zip(FULL.split(", "), status)))}
            for track, evidence, offset, status in fixture
        ]
        track_boxes = {}
        for index, row in enumerate(observations):
            left = 0.04 + index * 0.18
            track_boxes.setdefault(str(row["track_id"]), []).append(
                [row["offset_ms"], left, 0.1, left + 0.12, 0.9]
            )
        run_dir = store.root / "runs" / run
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "tracks.json").write_text(json.dumps(track_boxes), encoding="utf-8")
        store.publish(run, clip_id, 4000, "partial" if clip_id == "no-clock" else "full",
                      "{}", "{}", observations)
    store.add("queued", "school", "G888", "queued.mp4", None, "original")
    store.add("elsewhere", "admin", "G639", "elsewhere.mp4", None, "original")
    return run_ids


def encode_fixture(output: Path, color):
    subprocess.run(
        [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         f"color={color}:s=320x180:r=24:d=4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", str(output)],
        check=True,
    )
