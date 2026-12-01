"""Check the local prerequisites before importing footage."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from urllib.request import urlopen

from imageio_ffmpeg import get_ffmpeg_exe

from footage_search.models import Ollama
from footage_search.worker import detector_device


def main():
    model = Ollama()
    weights = Path(os.environ.get("FOOTAGE_DETECTOR", "models/yolo11n.pt"))
    errors = []
    print(f"Python {sys.version.split()[0]} | {sys.executable}")

    if weights.is_file():
        print(f"OK YOLO weights: {weights.resolve()}")
    else:
        errors.append(f"Missing YOLO weights: {weights.resolve()}")
    try:
        import cv2
        import torch
        import ultralytics

        device = detector_device()
        if device == "mps" and not torch.backends.mps.is_available():
            errors.append("MPS is unavailable. Set FOOTAGE_DEVICE=cpu.")
        elif (device.startswith("cuda") or device.split(",")[0].isdigit()) and not torch.cuda.is_available():
            errors.append("CUDA is unavailable in this PyTorch install. Set FOOTAGE_DEVICE=cpu.")
        else:
            print(f"OK Vision: OpenCV {cv2.__version__}, PyTorch {torch.__version__}, "
                  f"Ultralytics {ultralytics.__version__}, detector {device}")
    except (ImportError, OSError) as error:
        errors.append(f"Vision dependencies could not be imported: {error}")

    try:
        ffmpeg = get_ffmpeg_exe()
        subprocess.run([ffmpeg, "-version"], capture_output=True, check=True, timeout=10)
        print(f"OK FFmpeg: {ffmpeg}")
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        errors.append(f"FFmpeg could not run: {error}")

    try:
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE VIRTUAL TABLE smoke USING fts5(tokens)")
        print(f"OK SQLite {sqlite3.sqlite_version} with FTS5")
    except sqlite3.Error as error:
        errors.append(f"SQLite FTS5 is unavailable: {error}")

    try:
        with urlopen(f"{model.url}/api/tags", timeout=5) as response:
            installed = {item["name"] for item in json.load(response)["models"]}
        for tag in sorted({model.model, model.text_model}):
            if (tag if ":" in tag else f"{tag}:latest") in installed:
                print(f"OK Ollama: {tag}")
            else:
                errors.append(f"Missing Ollama model: run ollama pull {tag} on the Ollama host.")
    except (OSError, ValueError, KeyError) as error:
        errors.append(f"Ollama is unreachable or did not return a model list: {error}")

    for error in errors:
        print(f"ERROR {error}", file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
