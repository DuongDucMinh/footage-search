"""Synthetic media tests for live segment closure, playback, and timeline continuity."""
from __future__ import annotations

from pathlib import Path
import subprocess
import time

from imageio_ffmpeg import get_ffmpeg_exe

from footage_search.live.media import PersistentSegmenter


def make_synthetic_webm(path: Path):
    subprocess.run([
        get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
        "testsrc=size=160x120:rate=12:duration=8", "-c:v", "libvpx-vp9",
        "-deadline", "realtime", "-cpu-used", "8", str(path),
    ], check=True, timeout=20)
    return path.read_bytes()


def make_mediarecorder_timebase_webm(path: Path):
    """VFR WebM with a 1/1000 timebase but only about 15 actual frames/s."""
    subprocess.run([
        get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
        "testsrc=size=640x360:rate=1000:duration=4", "-vf", "select='not(mod(n,67))'",
        "-fps_mode", "vfr", "-enc_time_base", "1/1000", "-c:v", "libvpx-vp9",
        "-deadline", "realtime", "-cpu-used", "8", str(path),
    ], check=True, timeout=30)
    return path.read_bytes()


def probe(path: Path):
    result=subprocess.run([get_ffmpeg_exe(),"-hide_banner","-i",str(path),"-f","null","-"],
                          capture_output=True,text=True,timeout=20)
    lines=result.stderr.splitlines()
    stream=next(line for line in lines if "Stream #0:0" in line and "Video:" in line)
    import re
    dimensions=re.search(r"(\d{2,5})x(\d{2,5})",stream)
    frame_lines=[line for line in lines if re.search(r"\bframe=\s*\d+",line)]
    frame_count=int(re.search(r"\bframe=\s*(\d+)",frame_lines[-1]).group(1))
    duration_line=next(line for line in lines if "Duration:" in line)
    duration_text=re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)",duration_line)
    duration_seconds=int(duration_text.group(1))*3600+int(duration_text.group(2))*60+float(duration_text.group(3))
    return (int(dimensions.group(1)),int(dimensions.group(2))),frame_count,duration_seconds,stream


def test_closed_segments_are_playable_before_stop_and_cover_the_recorded_timeline(tmp_path):
    source = tmp_path / "fixture.webm"
    media = make_synthetic_webm(source)
    segmenter = PersistentSegmenter(tmp_path / "live-segments", segment_seconds=2)

    # Split one WebM stream into arbitrary recorder chunks. Later chunks continue
    # the same container stream and are not expected to decode on their own.
    chunks = [media[index:index + 12_000] for index in range(0, len(media), 12_000)]
    for seq, chunk in enumerate(chunks):
        segmenter.append(seq, chunk)

    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and not segmenter.segments():
        time.sleep(0.02)
    while time.monotonic() < deadline and len(segmenter.segments()) < 2:
        time.sleep(0.02)
    while_recording = segmenter.segments()
    assert while_recording, "FFmpeg did not close any segment while input remained open"
    assert all(row["path"].is_file() and row["size"] > 0 for row in while_recording)
    assert while_recording[-1]["end_ms"] < 8000

    # A closed segment must be independently decodable while the recorder still
    # owns the open input stream.
    subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i",
                    str(while_recording[0]["path"]), "-f", "null", "-"],
                   check=True, timeout=10)

    finalized = segmenter.finish()
    assert finalized[0]["start_ms"] == 0
    assert finalized[-1]["end_ms"] == 8000
    assert all(previous["end_ms"] == current["start_ms"]
               for previous, current in zip(finalized, finalized[1:]))
    assert all(row["path"].is_file() and row["size"] > 0 for row in finalized)


def test_mediarecorder_1000_timebase_does_not_duplicate_frames_or_upscale(tmp_path):
    source=tmp_path/"mediarecorder-clock.webm"
    media=make_mediarecorder_timebase_webm(source)
    # Assert the fixture exercises the r_frame_rate/timebase mismatch seen in Chrome.
    ffmpeg=get_ffmpeg_exe()
    input_probe=subprocess.run([ffmpeg,"-hide_banner","-i",str(source),"-f","null","-"],
                               capture_output=True,text=True,timeout=20)
    input_stream=next(line for line in input_probe.stderr.splitlines()
                      if "Stream #0:0" in line and "Video:" in line)
    assert "1k tbn" in input_stream and "1k fps" in input_stream

    segmenter=PersistentSegmenter(tmp_path/"clock-segments",segment_seconds=2)
    for seq,index in enumerate(range(0,len(media),16_000)):
        segmenter.append(seq,media[index:index+16_000])
    segments=segmenter.finish()

    assert len(segments)==2
    assert segments[0]["start_ms"]==0
    assert abs(segments[-1]["end_ms"]-4000)<=67
    assert all(previous["end_ms"]==current["start_ms"]
               for previous,current in zip(segments,segments[1:]))
    assert all(abs(row["end_ms"]-row["start_ms"]-2000)<=80 for row in segments[:-1])
    frame_counts=[]
    for segment in segments:
        dimensions,count,duration,stream=probe(segment["path"])
        assert dimensions==(640,360),stream
        assert count<=31, f"segment decoded {count} frames; suspected 1kfps duplication"
        assert abs(duration-2.0)<=1/15, f"encoded segment duration {duration:.3f}s disagrees with timeline"
        assert segment["size"]<1_500_000, f"2s segment unexpectedly large ({segment['size']} bytes)"
        frame_counts.append(count)
    assert sum(frame_counts)==60
