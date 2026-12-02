from __future__ import annotations

from datetime import datetime

from contextlib import asynccontextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from footage_search.models import ModelError, Ollama
from footage_search.retrieval import RetrievalUnavailable, SearchOptions
from footage_search.search import parse_date, search
from footage_search.storage import Store
from footage_search.visuals import TRACK_GAP_MS, playback_track, snapshot, track_intervals
from footage_search.worker import start_worker


STATIC = Path(__file__).with_name("static")


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=600)
    area: str | None = Field(default=None, max_length=100)
    interpret: bool = False
    local_time: str | None = Field(default=None, max_length=48)
    camera: str | None = None
    clip_id: str | None = None
    start: str | None = None
    end: str | None = None
    method: Literal["exhaustive", "bm25", "dense", "hybrid"] | None = None
    representation: Literal["whole", "chunk"] = "chunk"
    dense_language: Literal["vi", "en"] = "en"
    shortlist_limit: int = Field(50, ge=1, le=500)
    verify_limit: int = Field(12, ge=0, le=12)
    debug: bool = False
    progress_id: UUID | None = None


def create_app(root=None, engine=None, worker=True, embedder=None):
    model = engine if engine is not None else Ollama()
    searches = {}
    search_lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(Path(root or os.environ.get("FOOTAGE_ROOT", "data/local")))
        if worker:
            stopped, thread = start_worker(app.state.store, model)
        try:
            yield
        finally:
            if worker:
                stopped.set()
                thread.join(timeout=3)

    app = FastAPI(title="Tra cứu video", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", response_class=HTMLResponse)
    def homepage():
        page = (STATIC / "index.html").read_text(encoding="utf-8")
        for name in ("style.css", "app.js"):
            version = sha256((STATIC / name).read_bytes()).hexdigest()[:16]
            url = f"/static/{name}"
            page = page.replace(f'"{url}"', f'"{url}?v={version}"')
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    @app.get("/api/clips")
    def clips():
        store = app.state.store
        rows = store.clips()
        for clip in rows:
            clip["stats"] = json.loads(clip["stats"]) if clip["stats"] else None
            clip["preview_url"] = f"/media/clip-preview/{clip['clip_id']}?run={clip['published_run'] or ''}"
            clip["has_tracking"] = bool(clip["published_run"] and
                (store.root / "runs" / clip["published_run"] / "tracks.json").is_file())
        return rows

    @app.post("/api/clips", status_code=202)
    def upload(file: UploadFile = File(...), area: str = Form(...), camera: str = Form(...),
               recorded_at: str = Form(""), camera_name: str = Form("")):
        area, camera = area.strip(), camera.strip()
        camera_name = camera_name.strip()
        if not (0 < len(area) <= 100 and 0 < len(camera) <= 100):
            raise HTTPException(422, "Hãy nhập khu vực và camera, tối đa 100 ký tự.")
        if len(camera_name) > 100:
            raise HTTPException(422, "Tên camera tối đa 100 ký tự.")
        try:
            recorded = parse_date(recorded_at)
        except ValueError as exc:
            raise HTTPException(422, "Giờ ghi cần ngày giờ hợp lệ và độ lệch UTC.") from exc
        clip_id = uuid4().hex
        label = (file.filename or "Video").replace("\\", "/").rsplit("/", 1)[-1][:200] or "Video"
        suffix = Path(label).suffix.lower()
        source = Path("sources") / (clip_id + (suffix if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix) else ""))
        store = app.state.store
        destination = store.root / source
        destination.parent.mkdir(exist_ok=True)
        try:
            with destination.open("xb") as output:
                shutil.copyfileobj(file.file, output, length=1024 * 1024)
            store.add(clip_id, area, camera, label, recorded.isoformat() if recorded else None,
                      str(source), camera_name=camera_name)
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return {"clip_id": clip_id, "status": "queued"}

    @app.post("/api/clips/{clip_id}/retry", status_code=202)
    def retry(clip_id: str):
        try:
            return {"run_id": app.state.store.retry(clip_id), "status": "queued"}
        except FileNotFoundError as exc:
            raise HTTPException(404, "Tệp nguồn không còn. Hãy nạp lại clip.") from exc
        except ValueError as exc:
            raise HTTPException(409, "Clip đang được xử lý.") from exc

    @app.get("/api/search/progress/{progress_id}")
    def search_progress(progress_id: UUID):
        with search_lock:
            return searches.get(progress_id)

    @app.post("/api/search")
    def find(request: SearchRequest):
        if not request.query.strip():
            raise HTTPException(422, "Hãy nhập yêu cầu tra cứu.")
        progress_id = request.progress_id
        if progress_id is not None:
            with search_lock:
                if progress_id in searches:
                    raise HTTPException(409, "Mã tiến độ đang được sử dụng.")
                searches[progress_id] = {"percent": 0, "stage": "scope"}

        def report(percent, stage):
            with search_lock:
                searches[progress_id] = {"percent": percent, "stage": stage}

        try:
            start, end = parse_date(request.start), parse_date(request.end)
            if start and end and start > end:
                raise ValueError("Giờ kết thúc cần bằng hoặc sau giờ bắt đầu.")
            options = SearchOptions(
                method=request.method or os.environ.get("FOOTAGE_SEARCH_METHOD", "bm25"),
                representation=request.representation, dense_language=request.dense_language,
                shortlist_limit=request.shortlist_limit, verify_limit=request.verify_limit,
                debug=request.debug,
            )
            interpret_at = (parse_date(request.local_time) or datetime.now().astimezone()) if request.interpret else None
            return search(app.state.store, model, request.query.strip(), (request.area or "").strip() or None,
                          request.camera, request.clip_id, start, end, options=options, embedder=embedder,
                          interpret_at=interpret_at, progress=report if progress_id is not None else None)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (ModelError, RetrievalUnavailable) as exc:
            raise HTTPException(503, str(exc)) from exc
        finally:
            if progress_id is not None:
                with search_lock:
                    searches.pop(progress_id, None)

    @app.get("/media/video/{run_id}")
    def video(run_id: str):
        store = app.state.store
        path = store.root / "runs" / run_id / "video.mp4"
        if not store.published(run_id) or not path.is_file():
            raise HTTPException(404, "Không tìm thấy video.")
        return FileResponse(path, media_type="video/mp4")

    @app.get("/media/evidence/{run_id}/{evidence_id}")
    def evidence(run_id: str, evidence_id: str):
        store = app.state.store
        if not store.published(run_id, evidence_id):
            raise HTTPException(404, "Không tìm thấy ảnh bằng chứng.")
        directory = store.root / "runs" / run_id
        for filename in (f"{evidence_id}.preview.jpg", f"{evidence_id}.jpg"):
            path = directory / filename
            if path.is_file():
                return FileResponse(path, media_type="image/jpeg")
        raise HTTPException(404, "Không tìm thấy ảnh bằng chứng.")

    @app.get("/api/evidence/{run_id}/{evidence_id}")
    def evidence_details(run_id: str, evidence_id: str):
        store = app.state.store
        result = store.track_evidence(run_id, evidence_id)
        if result is None:
            raise HTTPException(404, "Không tìm thấy ảnh bằng chứng.")
        track_id, frames = result
        directory = store.root / "runs" / run_id
        target = next(frame for frame in frames if frame["evidence_id"] == evidence_id)
        samples = playback_track(directory, track_id, target["offset_ms"])
        boxes = {row[0]: row[1:] for row in samples}
        return {"samples": samples, "intervals": track_intervals(samples),
                "max_gap_ms": TRACK_GAP_MS, "linked": False, "frames": [
            {**frame, "box": boxes.get(frame["offset_ms"]),
             "url": f"/media/scene/{run_id}/{frame['evidence_id']}",
             "preview_url": f"/media/evidence/{run_id}/{frame['evidence_id']}"}
            for frame in frames
            if frame["evidence_id"] == evidence_id or frame["offset_ms"] in boxes
        ]}

    @app.get("/media/scene/{run_id}/{evidence_id}")
    def evidence_scene(run_id: str, evidence_id: str):
        store = app.state.store
        result = store.track_evidence(run_id, evidence_id)
        if result is None:
            raise HTTPException(404, "Không tìm thấy ảnh bằng chứng.")
        _, frames = result
        offset = next(frame["offset_ms"] for frame in frames if frame["evidence_id"] == evidence_id)
        directory = store.root / "runs" / run_id
        path = directory / f"{evidence_id}.scene.jpg"
        if not snapshot(directory / "video.mp4", path, offset):
            raise HTTPException(404, "Không đọc được frame tại mốc này.")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/media/clip-preview/{clip_id}")
    def clip_preview(clip_id: str):
        store = app.state.store
        row = store.clip_visual(clip_id)
        if row is None:
            raise HTTPException(404, "Không tìm thấy clip.")
        if row["published_run"]:
            directory = store.root / "runs" / row["published_run"]
            source = directory / "video.mp4"
            path = directory / "poster.jpg"
            offset = min(5000, row["duration_ms"] // 5)
        else:
            source = store.root / row["source"]
            path = store.root / "posters" / f"{clip_id}.jpg"
            offset = 0
        if not snapshot(source, path, offset):
            raise HTTPException(404, "Chưa có ảnh xem trước cho clip.")
        return FileResponse(path, media_type="image/jpeg")

    return app


app = create_app()
