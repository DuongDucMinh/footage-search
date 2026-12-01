from __future__ import annotations

from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import re
import shutil
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from footage_search.models import ModelError, Ollama
from footage_search.retrieval import RetrievalUnavailable, SearchOptions
from footage_search.search import parse_date, search
from footage_search.storage import Store
from footage_search.visuals import snapshot, track_samples
from footage_search.worker import start_worker


STATIC = Path(__file__).with_name("static")


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=600)
    area: str = Field(min_length=1, max_length=100)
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


def create_app(root=None, engine=None, worker=True, embedder=None):
    model = engine if engine is not None else Ollama()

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

    @app.get("/")
    def homepage():
        return FileResponse(STATIC / "index.html")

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
               recorded_at: str = Form("")):
        area, camera = area.strip(), camera.strip()
        if not (0 < len(area) <= 100 and 0 < len(camera) <= 100):
            raise HTTPException(422, "Hãy nhập khu vực và camera, tối đa 100 ký tự.")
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
            store.add(clip_id, area, camera, label, recorded.isoformat() if recorded else None, str(source))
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

    @app.post("/api/search")
    def find(request: SearchRequest):
        if not request.query.strip() or not request.area.strip():
            raise HTTPException(422, "Hãy nhập mô tả và chọn khu vực.")
        try:
            start, end = parse_date(request.start), parse_date(request.end)
            if start and end and start > end:
                raise ValueError("Giờ kết thúc cần bằng hoặc sau giờ bắt đầu.")
            options = SearchOptions(
                method=request.method or os.environ.get("FOOTAGE_SEARCH_METHOD", "exhaustive"),
                representation=request.representation, dense_language=request.dense_language,
                shortlist_limit=request.shortlist_limit, verify_limit=request.verify_limit,
                debug=request.debug,
            )
            return search(app.state.store, model, request.query.strip(), request.area,
                          request.camera, request.clip_id, start, end, options=options, embedder=embedder)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (ModelError, RetrievalUnavailable) as exc:
            raise HTTPException(503, str(exc)) from exc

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
        samples = track_samples(directory, track_id)
        boxes = {row[0]: row[1:] for row in samples}
        return {"samples": samples, "frames": [
            {**frame, "box": boxes.get(frame["offset_ms"]),
             "url": f"/media/scene/{run_id}/{frame['evidence_id']}",
             "preview_url": f"/media/evidence/{run_id}/{frame['evidence_id']}"}
            for frame in frames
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
