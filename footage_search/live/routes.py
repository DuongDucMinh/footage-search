"""Cloud profile API for durable live sessions and frozen searches."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from footage_search.retrieval import SearchOptions, verify
from footage_search.captions import facts_for_row
from footage_search.search import parse_date, search
from footage_search.models import ModelError
from footage_search.retrieval import RetrievalUnavailable
from footage_search.tracing import Trace
from .store import LiveCapacityError, LiveConflict, LiveNotFound, LiveStore, LiveTrackingUnavailable
from .scheduler import CaptionScheduler, FairModelGate
from .playback import PlaybackConflict, PlaybackError, PlaybackMaterializer
from .tracks import legacy_track_alias


class CreateSession(BaseModel):
    area: str = Field(min_length=1, max_length=100)
    camera: str = Field(min_length=1, max_length=100)
    camera_name: str | None = Field(default=None, max_length=100)
    recorded_at: str | None = Field(default=None, max_length=48)
    video_mime_type: str = Field(default="video/webm", max_length=64)
    chunk_duration_ms: int = Field(default=2000, ge=500, le=10000)


class LiveSearch(BaseModel):
    query: str = Field(min_length=1, max_length=600)
    criteria: list[tuple[str,str]] | None = None
    snapshot_version: int | None = Field(default=None, ge=0)
    as_of_ms: int | None = Field(default=None, ge=0)
    tracking_snapshots: dict[str,dict] | None = None
    tracking_anchors: dict[str,dict] | None = None
    area: str | None = Field(default=None, max_length=100)
    camera: str | None = None
    start: str | None = None
    end: str | None = None
    method: Literal["exhaustive", "bm25", "dense", "hybrid"] = "bm25"
    representation: Literal["whole","chunk"] = "chunk"
    dense_language: Literal["vi","en"] = "en"
    debug: bool = False
    shortlist_limit: int = Field(50, ge=1, le=500)
    verify_limit: int = Field(12, ge=0, le=12)


class SnapshotRequest(BaseModel):
    session_ids: list[str] = Field(min_length=1,max_length=200)


class PreviewQuery(BaseModel):
    query: str = Field(min_length=1,max_length=600)


class PreviewMatches(BaseModel):
    criteria: list[tuple[str,str]] = Field(default_factory=list,max_length=16)
    since_ms: int = Field(ge=0)
    track_ids: list[str] = Field(default_factory=list,max_length=100)


class TrackingBatch(BaseModel):
    generation_id: str = Field(min_length=32,max_length=32)
    batch_seq: int = Field(ge=0)
    start_ms: int = Field(ge=0)
    through_ms: int = Field(ge=0)
    kind: Literal["capture","backfill"] = "capture"
    final: bool = False
    # Compact entries: [offset_ms, raw_tracker_id, x1_q, y1_q, x2_q, y2_q],
    # with normalized bbox coordinates quantized to uint16.
    samples: list[list[int]] = Field(default_factory=list,max_length=10000)


class TrackingBackfillMap(BaseModel):
    generation_id: str = Field(min_length=32,max_length=32)
    evidence_ids: list[str] = Field(min_length=1,max_length=10000)
    legacy_recheck: bool = False


class UpperBodyReview(BaseModel):
    status: Literal["match","mismatch","unknown"]
    reason: str = Field(min_length=1,max_length=1000)
    model: str = Field(min_length=1,max_length=200)
    crop_sha256: str = Field(min_length=64,max_length=64)
    scene_sha256: str | None = Field(default=None,min_length=64,max_length=64)
    target_confirmed: bool = False


class GarmentReview(BaseModel):
    fact_key: str = Field(min_length=64,max_length=64)
    status: Literal["match","mismatch","unknown"]
    reason: str = Field(min_length=1,max_length=1000)
    model: str = Field(min_length=1,max_length=200)
    crop_sha256: str = Field(min_length=64,max_length=64)
    scene_sha256: str = Field(min_length=64,max_length=64)


def register_cloud_routes(app, model, root: Path, *, store=None, clock=None,
                          scheduler=None, model_gate=None):
    live = store or LiveStore(root)
    app.state.live_store = live
    playback = PlaybackMaterializer(live)
    app.state.live_playback = playback
    gate=model_gate or FairModelGate()
    scheduler = scheduler or CaptionScheduler(
        live,model,
        max_jobs=int(__import__("os").environ.get("LIVE_CAPTION_MAX_JOBS","128")),
        max_bytes=int(__import__("os").environ.get("LIVE_CAPTION_MAX_BYTES","32000000")),
        ttl_seconds=float(__import__("os").environ.get("LIVE_CAPTION_TTL_SECONDS","30")),
        media_wait_seconds=float(__import__("os").environ.get("LIVE_MEDIA_WAIT_SECONDS","15")),
        refresh_interval_ms=int(__import__("os").environ.get("LIVE_TRACK_REFRESH_MS","6000")),
        clock=clock or __import__("time").monotonic,model_gate=gate)
    app.state.live_caption_scheduler = scheduler
    app.state.live_model_gate=gate
    if hasattr(scheduler,"close"):
        app.router.add_event_handler("shutdown",scheduler.close)
    token=__import__("os").environ.get("LIVE_BACKEND_TOKEN")
    if token:
        @app.middleware("http")
        async def require_live_token(request, call_next):
            if request.url.path.startswith(("/api/live/","/internal/live/")) and request.headers.get("authorization") != f"Bearer {token}":
                return JSONResponse({"detail":"Unauthorized live backend request"},status_code=401)
            return await call_next(request)

    @app.get("/api/live/config")
    def live_config():
        return {"enabled":True,"role":"cloud","protocol_version":2,
                "capabilities":["frozen_snapshots","federated_search","session_catalog","independent_tracking_v1"],
                "window_ms":5000,"max_jobs":scheduler.max_jobs,
                "max_candidate_bytes":scheduler.max_bytes,
                "track_refresh_interval_ms":scheduler.refresh_interval_ms,
                "min_free_bytes":live.min_free_bytes,
                "free_bytes":live.free_bytes()}

    @app.get("/api/live/sessions")
    def list_sessions():
        return live.list()

    @app.post("/internal/live/snapshots")
    def freeze_snapshots(body: SnapshotRequest):
        snapshots=live.snapshots(body.session_ids)
        return {"snapshots":snapshots,
                "missing_session_ids":[session_id for session_id in dict.fromkeys(body.session_ids)
                                       if session_id not in snapshots]}

    @app.post("/api/live/sessions", status_code=201)
    def create_session(body: CreateSession):
        area,camera=body.area.strip(),body.camera.strip()
        if not area or not camera:
            raise HTTPException(422,"Area và camera không được để trống.")
        if body.recorded_at:
            try:
                parse_date(body.recorded_at)
            except (TypeError,ValueError) as exc:
                raise HTTPException(422,"Giờ ghi cần ngày giờ hợp lệ kèm múi giờ hoặc độ lệch UTC.") from exc
        if not body.video_mime_type.casefold().startswith("video/webm"):
            raise HTTPException(415,"Live MVP currently accepts Chrome WebM MediaRecorder streams.")
        try:
            row=live.create(area,camera,body.camera_name,body.recorded_at,
                            video_mime_type=body.video_mime_type,chunk_duration_ms=body.chunk_duration_ms)
        except LiveCapacityError as exc:
            raise HTTPException(507,str(exc)) from exc
        return {**row,"timebase":{"unit":"ms","origin":"media_start"},
                "chunk_duration_ms":body.chunk_duration_ms,
                "spool_limit_bytes":int(__import__("os").environ.get("LIVE_SPOOL_MAX_BYTES","1000000000")),
                "timeline_url":f"/api/live/sessions/{row['session_id']}/timeline"}

    @app.get("/api/live/sessions/{session_id}")
    def session_status(session_id: str):
        row = live.get(session_id)
        if not row:
            raise HTTPException(404, "Không tìm thấy phiên live.")
        timeline = live.timeline(session_id)
        obs_count = len(live.snapshot(session_id)[2])
        row["capture"] = {"last_segment_seq": timeline[-1]["seq"] if timeline else -1,
                          "recorded_until_ms": timeline[-1]["end_ms"] if timeline else 0}
        row["cloud"] = {"uploaded_until_ms": row["media_uploaded_until_ms"],
                        "contiguous_until_ms": row["published_through_ms"],
                        "published_through_ms": row["published_through_ms"], "version": row["version"]}
        row["stats"] = json.loads(row["stats"] or "{}")
        row["stats"].setdefault("completed", obs_count)
        with live.connect() as db:
            windows=[dict(item) for item in db.execute("SELECT pending,admitted,skipped FROM live_windows WHERE session_id=?",(session_id,))]
        row["stats"]["pending"] = sum(item["pending"] for item in windows)
        row["stats"]["admitted"] = sum(item["admitted"] for item in windows)
        row["stats"]["skipped"] = sum(item["skipped"] for item in windows)
        return row

    @app.get("/api/live/sessions/{session_id}/timeline")
    def timeline(session_id: str):
        try:
            return [{"seq": row["seq"], "start_ms": row["start_ms"], "end_ms": row["end_ms"],
                     "size": row["size"], "url": f"/api/live/sessions/{session_id}/segments/{row['seq']}"}
                    for row in live.timeline(session_id)]
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc

    @app.post("/api/live/sessions/{session_id}/preview-query")
    def preview_query(session_id: str, body: PreviewQuery):
        if not live.get(session_id):
            raise HTTPException(404,"Không tìm thấy phiên live.")
        if not body.query.strip():
            raise HTTPException(422,"Nhập mô tả ngoại hình để tô sáng.")
        try:
            with gate:
                criteria=model.parse(body.query.strip())
        except (ValueError,ModelError) as exc:
            raise HTTPException(422,str(exc)) from exc
        if (not criteria or len(criteria)>16 or
                any(not label.strip() or not english.strip() for label,english in criteria)):
            raise HTTPException(422,"Cần 1–16 đặc điểm ngoại hình tại cùng một thời điểm.")
        return {"criteria":criteria}

    @app.post("/api/live/sessions/{session_id}/preview-matches")
    def preview_matches(session_id: str, body: PreviewMatches):
        if not live.get(session_id):
            raise HTTPException(404,"Không tìm thấy phiên live.")
        if any(not label.strip() or not english.strip() or len(label)>200 or len(english)>300
               for label,english in body.criteria):
            raise HTTPException(422,"Đặc điểm truy vấn không hợp lệ.")
        if any(not track_id or len(track_id)>150 for track_id in body.track_ids):
            raise HTTPException(422,"Track ID không hợp lệ.")
        # Version 0 is a completed caption awaiting window publication. This
        # endpoint is deliberately provisional and never changes search snapshots.
        with live.connect() as db:
            if body.track_ids:
                # The person readout needs the latest caption for each visible
                # track even when Qwen took longer than the match freshness window.
                rows=[]
                for track_id in dict.fromkeys(body.track_ids):
                    row=db.execute(
                        "SELECT * FROM observations WHERE session_id=? AND track_id=? ORDER BY offset_ms DESC LIMIT 1",
                        (session_id,track_id)).fetchone()
                    if row is not None:
                        rows.append(dict(row))
            else:
                rows=[dict(row) for row in db.execute(
                    "SELECT * FROM observations WHERE session_id=? AND offset_ms>=? ORDER BY offset_ms DESC LIMIT 300",
                    (session_id,body.since_ms))]
        for row in rows:
            row["facts"]=json.loads(row["facts"]) if row["facts"] else None
            row["evidence_overlap_ambiguous"]=bool(row["overlap_detected"])
        latest_rows=[]
        seen_tracks=set()
        for row in rows:
            if row["track_id"] not in seen_tracks:
                seen_tracks.add(row["track_id"])
                latest_rows.append(row)
        verdicts={}
        if body.criteria:
            verdicts,_=verify(model,latest_rows,body.criteria,SearchOptions(verify_limit=0),Trace("live_preview"))
        matches={}
        people=[]
        for row in latest_rows:
            people.append({"track_id":row["track_id"],"evidence_id":row["evidence_id"],
                "offset_ms":row["offset_ms"],"provisional":row["version"]==0,
                "overlap_ambiguous":row["evidence_overlap_ambiguous"],
                "features":[{"relation":fact["relation"],"description":fact["description"]}
                            for fact in facts_for_row(row)]})
            if (body.criteria and row["offset_ms"]>=body.since_ms and
                    all(item["status"]=="match" for item in verdicts[row["evidence_id"]])):
                matches[row["track_id"]]={"track_id":row["track_id"],
                    "evidence_id":row["evidence_id"],"offset_ms":row["offset_ms"],
                    "provisional":row["version"]==0}
        return {"matches":list(matches.values()),"people":people}

    @app.post("/internal/live/sessions/{session_id}/track-batches")
    def append_tracking_batch(session_id: str, body: TrackingBatch):
        try:
            return live.append_tracking_batch(session_id,body.generation_id,body.batch_seq,
                                              body.start_ms,body.through_ms,body.samples,
                                              kind=body.kind,final=body.final)
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy phiên live.") from exc
        except LiveCapacityError as exc:
            raise HTTPException(507,str(exc)) from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.get("/api/live/sessions/{session_id}/tracking")
    def tracking(session_id: str, track_id: str, track_version: int | None = None,
                 evidence_id: str | None = None,
                 start_ms: int | None = None, end_ms: int | None = None):
        try:
            return live.tracking_samples(session_id,track_id,track_version=track_version,
                                         evidence_id=evidence_id,start_ms=start_ms,end_ms=end_ms)
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy phiên live.") from exc
        except LiveTrackingUnavailable as exc:
            raise HTTPException(404,str(exc)) from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.post("/internal/live/sessions/{session_id}/tracking-backfill-map")
    def map_tracking_backfill(session_id: str, body: TrackingBackfillMap):
        try:
            return live.create_tracking_backfill_map(session_id,body.generation_id,body.evidence_ids,
                                                     legacy_recheck=body.legacy_recheck)
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy phiên live.") from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.put("/api/live/sessions/{session_id}/segments/{seq}")
    async def commit_segment(session_id: str, seq: int, request: Request,
                             start_ms: int, end_ms: int, sha256: str | None = None):
        try:
            try:
                live.ensure_capacity(int(request.headers.get("content-length","0")))
            except ValueError as exc:
                raise HTTPException(400,"Invalid Content-Length.") from exc
            result = live.commit_segment(session_id, seq, await request.body(), start_ms, end_ms,
                                         sha256 or request.headers.get("x-content-sha256"))
            row = live.timeline(session_id)[seq]
            return {**result, "committed": True, "start_ms": row["start_ms"],
                    "end_ms": row["end_ms"], "media_url": f"/api/live/sessions/{session_id}/segments/{seq}"}
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc
        except LiveCapacityError as exc:
            raise HTTPException(507,str(exc)) from exc
        except LiveConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/live/sessions/{session_id}/segments/{seq}")
    def segment(session_id: str, seq: int):
        rows = live.timeline(session_id)
        row = next((item for item in rows if item["seq"] == seq), None)
        if row is None:
            raise HTTPException(404, "Chưa có đoạn video đã hoàn tất.")
        return FileResponse(live.media / session_id / row["path"], media_type="video/mp4")

    @app.get("/api/live/sessions/{session_id}/video/manifest")
    def playback_manifest(session_id: str, through_ms: int | None = None):
        try:
            snapshot = playback.prepare(session_id, through_ms)
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc
        except LiveCapacityError as exc:
            raise HTTPException(507, str(exc)) from exc
        except PlaybackConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except PlaybackError as exc:
            raise HTTPException(503, str(exc)) from exc
        url = f"/api/live/sessions/{session_id}/video?through_ms={snapshot.through_ms}"
        return {"url": url, "through_ms": snapshot.through_ms,
                "media_version": snapshot.version, "etag": f'"{snapshot.version}"',
                "size": snapshot.size}

    @app.get("/api/live/sessions/{session_id}/video")
    def playback_video(session_id: str, through_ms: int | None = None):
        try:
            snapshot = playback.prepare(session_id, through_ms, lease=True)
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc
        except LiveCapacityError as exc:
            raise HTTPException(507, str(exc)) from exc
        except PlaybackConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except PlaybackError as exc:
            raise HTTPException(503, str(exc)) from exc
        return FileResponse(snapshot.path, media_type="video/mp4",
            headers={"ETag": f'"{snapshot.version}"', "Accept-Ranges": "bytes",
                     "Cache-Control": "private, max-age=31536000, immutable",
                     "X-Video-Through-Ms": str(snapshot.through_ms),
                     "X-Video-Version": snapshot.version},
            background=BackgroundTask(snapshot.release))

    @app.post("/internal/live/sessions/{session_id}/observations",status_code=202)
    def publish_observation(session_id: str, body: dict):
        try:
            session=live.get(session_id)
            if not session:
                raise LiveNotFound
            if session["status"] != "recording":
                raise LiveConflict("session is finalizing or stopped")
            window_seq=int(body["window_seq"])
            start=int(body.get("window_start_ms",window_seq*5000))
            live.open_window(session_id,window_seq,start,int(body.get("window_end_ms",start+5000)))
            return scheduler.submit(session_id,body)
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        except LiveCapacityError as exc:
            raise HTTPException(507,str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(422, "Candidate payload không hợp lệ.") from exc

    @app.put("/internal/live/sessions/{session_id}/windows/{window_seq}")
    def open_window(session_id: str, window_seq: int, start_ms: int, end_ms: int):
        try:
            live.open_window(session_id,window_seq,start_ms,end_ms)
            return {"window_seq":window_seq,"state":"open"}
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy phiên live.") from exc
        except (LiveConflict,ValueError) as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.post("/internal/live/sessions/{session_id}/windows/{window_seq}/close")
    def close_window(session_id: str, window_seq: int, body: dict):
        try:
            return live.close_window(session_id,window_seq,partial=bool(body.get("partial")),
                                     end_ms=body.get("end_ms"),reason=body.get("reason"))
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy phiên live.") from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.post("/internal/live/sessions/{session_id}/windows/{window_seq}/skip")
    def skip_window_candidate(session_id:str,window_seq:int,body:dict):
        try:
            live.skip_candidate(session_id,window_seq,str(body.get("reason","local_sample_skipped")))
            return {"window_seq":window_seq,"skipped":True}
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy phiên live.") from exc

    @app.post("/api/live/sessions/{session_id}/search")
    def search_session(session_id: str, body: LiveSearch):
        try:
            session, version, observations = live.snapshot_at(session_id,body.snapshot_version)
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        run_id = session_id
        tracking_snapshots = (live.tracking_snapshot(session_id) if body.tracking_snapshots is None
                              else body.tracking_snapshots)
        tracking_anchors = (live.tracking_anchors_snapshot(session_id) if body.tracking_anchors is None
                            else body.tracking_anchors)
        for row in observations:
            row["source_track_id"]=row["track_id"]
            row["track_id"]=legacy_track_alias(session_id,str(row["track_id"])) or row["track_id"]
            row.update(run_id=run_id, track_id=str(row["track_id"]))
            row["facts"] = json.loads(row["facts"]) if row["facts"] else None
            if row.get("garment_reviews"):
                # Exhaustive and whole-caption retrieval must not reintroduce
                # an image-rejected garment from the unmodified source caption.
                from footage_search.captions import format_facts
                row["caption"] = format_facts(row["facts"] or [])

        class SnapshotStore:
            root = live.root
            def connect(self):
                return live.connect()
            def clips(self):
                return [{"clip_id":session_id,"area":session["area"],"camera":session["camera"],
                         "label":session["label"],"recorded_at":session["recorded_at"],
                         "published_run":run_id if observations else None,
                         "status":"ready" if observations else session["status"],
                         "duration_ms":session["published_through_ms"],"coverage":"partial"}]
            def observations(self, selected):
                return [dict(row) for row in observations] if selected == run_id else []
            def garment_images(self, row):
                import subprocess
                from imageio_ffmpeg import get_ffmpeg_exe
                directory=(live.media/session_id).resolve()
                def image(name):
                    path=(directory/name).resolve() if name else None
                    if path is None or path.parent!=directory or not path.is_file():
                        raise ValueError('evidence image unavailable')
                    return path.read_bytes()
                scene=image(row.get('scene_path'))
                crop=image(row.get('crop_path'))
                box=json.loads(row['bbox']) if row.get('bbox') else None
                if not box or len(box)!=4 or any(not 0<=float(x)<=1 for x in box):
                    raise ValueError('target scene or bbox unavailable')
                left,top,right,bottom=map(float,box)
                if right<=left or bottom<=top:
                    raise ValueError('invalid target bbox')
                draw=f'drawbox=x=iw*{left}:y=ih*{top}:w=iw*{right-left}:h=ih*{bottom-top}:color=green:t=3'
                result=subprocess.run([get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-i','pipe:0',
                                       '-vf',draw,'-frames:v','1','-f','image2pipe','-vcodec','mjpeg','pipe:1'],
                                      input=scene,capture_output=True,timeout=15,check=False)
                if result.returncode or not result.stdout:
                    raise ValueError('unable to mark target')
                return result.stdout,crop

        try:
            options = SearchOptions(method=body.method,representation=body.representation,
                                    dense_language=body.dense_language,debug=body.debug,
                                    shortlist_limit=body.shortlist_limit,verify_limit=body.verify_limit)
            with gate:
                start=parse_date(body.start); end=parse_date(body.end)
                result = search(SnapshotStore(), model, body.query.strip(), body.area or session["area"],
                                body.camera or session["camera"], session_id, start,end,
                                options=options,criteria=body.criteria)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except (ModelError,RetrievalUnavailable) as exc:
            raise HTTPException(503,str(exc)) from exc
        result["as_of_version"] = version
        result["as_of_ms"] = body.as_of_ms if body.as_of_ms is not None else session["published_through_ms"]
        result["session_id"] = session_id
        result["tracking_snapshots"] = tracking_snapshots
        source_tracks={row["evidence_id"]:str(row.get("source_track_id") or row.get("track_id") or "")
                       for row in observations}
        for item in result["results"]:
            evidence_id = item["evidence_id"]
            source_track_id=str(item.get("source_track_id") or source_tracks.get(evidence_id) or item.get("track_id") or "")
            import re
            track_match=re.fullmatch(rf"{re.escape(session_id)}:g([0-9a-f]{{32}}):[0-9]+",source_track_id)
            anchor=tracking_anchors.get(evidence_id)
            generation_id=track_match.group(1) if track_match else (anchor.get("generation_id") if anchor else None)
            pinned=tracking_snapshots.get(generation_id) if generation_id else None
            item["session_id"] = session_id
            item["source_key"] = f"live:{session_id}"
            item["source_type"] = "live"
            item["source_track_id"] = source_track_id
            item["tracking_available"] = bool(pinned)
            if pinned:
                item["track_generation"]=generation_id
                item["track_version"]=int(pinned["track_version"])
                item["track_through_ms"]=int(pinned["track_through_ms"])
                item["tracking_complete"]=bool(pinned.get("complete"))
                item["track_anchor"]=anchor
            item["evidence_url"] = f"/api/live/sessions/{session_id}/evidence/{evidence_id}?version={version}" + (f"&track_version={item['track_version']}" if pinned else "")
            item["scene_url"] = f"/api/live/sessions/{session_id}/images/{evidence_id}/scene"
            item["thumbnail_url"] = f"/api/live/sessions/{session_id}/images/{evidence_id}/crop"
            segment=live.segment_for(session_id,int(item["offset_ms"]))
            segment_url=f"/api/live/sessions/{session_id}/segments/{segment['seq']}" if segment else None
            item["segment"]={"url":segment_url,"start_ms":segment["start_ms"] if segment else None,
                             "end_ms":segment["end_ms"] if segment else None,
                             "seek_ms":max(0,int(item["offset_ms"])-segment["start_ms"]) if segment else None}
            item["media_url"] = segment_url
        return result

    @app.get("/api/live/sessions/{session_id}/evidence/{evidence_id}")
    def evidence(session_id: str, evidence_id: str, version: int | None = None,
                 track_version: int | None = None):
        try:
            session, current_version, rows = live.snapshot_at(session_id,version)
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc
        target = next((row for row in rows if row["evidence_id"] == evidence_id and
                       (version is None or row["version"] <= version)), None)
        if not target:
            raise HTTPException(404, "Không tìm thấy bằng chứng trong snapshot.")
        timeline_rows = live.timeline(session_id)
        segment = next((r for r in timeline_rows if r["seq"] == target["segment_seq"]), None)
        if segment is None:
            segment = next((r for r in timeline_rows if r["start_ms"] <= target["offset_ms"] < r["end_ms"]), None)
        start_ms = segment["start_ms"] if segment else 0
        def grouped(track_id):
            return legacy_track_alias(session_id,str(track_id)) or track_id
        related = [r for r in rows if grouped(r["track_id"]) == grouped(target["track_id"]) and
                   abs(r["offset_ms"] - target["offset_ms"]) <= 12_000 and
                   (version is None or r["version"] <= version)]
        video_through_ms = 0
        for expected_seq, media_row in enumerate(timeline_rows):
            if media_row["seq"] != expected_seq or media_row["start_ms"] != video_through_ms:
                break
            video_through_ms = int(media_row["end_ms"])
        tracking=None
        if track_version is not None:
            try:
                tracking=live.tracking_samples(session_id,target["track_id"],evidence_id=evidence_id,
                                               track_version=track_version)
            except LiveTrackingUnavailable:
                pass
            except LiveConflict as exc:
                raise HTTPException(409,str(exc)) from exc
        return {"session_id":session_id,"evidence_id":evidence_id,"track_id":grouped(target["track_id"]),
                "source_track_id":target["track_id"],"reviews":target.get("reviews",[]),
                "offset_ms":target["offset_ms"],"caption":target["caption"],
                "caption_style":target["caption_style"],"facts":json.loads(target["facts"]) if target["facts"] else None,
                "scene_url":f"/api/live/sessions/{session_id}/images/{evidence_id}/scene",
                "crop_url":f"/api/live/sessions/{session_id}/images/{evidence_id}/crop",
                "preview_url":f"/api/live/sessions/{session_id}/images/{evidence_id}/crop",
                "segment_url":f"/api/live/sessions/{session_id}/segments/{segment['seq']}" if segment else None,
                "segment_start_ms":start_ms,"segment_end_ms":segment["end_ms"] if segment else None,
                "full_video_url":(f"/api/live/sessions/{session_id}/video?through_ms={video_through_ms}"
                                  if video_through_ms > 0 else None),
                "video_through_ms":video_through_ms or None,
                "track_generation":tracking["generation_id"] if tracking else None,
                "track_version":tracking["track_version"] if tracking else None,
                "track_through_ms":tracking["track_through_ms"] if tracking else None,
                "tracking_complete":tracking["complete"] if tracking else False,
                "tracking_kind":tracking["kind"] if tracking else None,
                "tracking_url":(f"/api/live/sessions/{session_id}/tracking?track_id={target['track_id']}&evidence_id={evidence_id}&track_version={tracking['track_version']}"
                                if tracking else None),
                "track_anchor":tracking["anchor"] if tracking else None,
                "seek_ms":max(0,target["offset_ms"]-start_ms),
                "track":[{"offset_ms":r["offset_ms"],"bbox":json.loads(r["bbox"]) if r["bbox"] else None,
                          "evidence_id":r["evidence_id"]} for r in related]}

    @app.post("/internal/live/sessions/{session_id}/evidence/{evidence_id}/upper-body-review")
    def upper_body_review(session_id: str, evidence_id: str, body: UpperBodyReview):
        try:
            return live.record_upper_body_review(session_id,evidence_id,**body.model_dump())
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy bằng chứng đã công bố.") from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.post("/internal/live/sessions/{session_id}/evidence/{evidence_id}/garment-review")
    def garment_review(session_id: str, evidence_id: str, body: GarmentReview):
        try:
            return live.record_garment_review(session_id,evidence_id,**body.model_dump())
        except LiveNotFound as exc:
            raise HTTPException(404,"Không tìm thấy bằng chứng đã công bố.") from exc
        except LiveConflict as exc:
            raise HTTPException(409,str(exc)) from exc

    @app.get("/api/live/sessions/{session_id}/images/{evidence_id}/{kind}")
    def evidence_image(session_id: str, evidence_id: str, kind: Literal["crop","scene"]):
        _, _, rows = live.snapshot(session_id)
        row = next((r for r in rows if r["evidence_id"] == evidence_id), None)
        if not row:
            raise HTTPException(404, "Không tìm thấy ảnh bằng chứng.")
        return FileResponse(live.media/session_id/row["crop_path" if kind == "crop" else "scene_path"], media_type="image/jpeg")

    @app.post("/api/live/sessions/{session_id}/stop")
    def stop(session_id: str, partial: bool = False):
        try:
            live.begin_stop(session_id)
            timer=__import__("time")
            deadline=timer.monotonic()+float(__import__("os").environ.get("LIVE_STOP_DEADLINE_SECONDS","15"))
            while timer.monotonic()<deadline:
                with live.connect() as db:
                    pending=db.execute("SELECT COALESCE(SUM(pending),0) FROM live_windows WHERE session_id=?",(session_id,)).fetchone()[0]
                if not pending:
                    break
                timer.sleep(.1)
            if pending:
                partial=True
            # Close explicit empty windows too; otherwise watermark can lag even when
            # the local frame worker has drained on stop.
            with live.connect() as db:
                windows=[dict(row) for row in db.execute("SELECT window_seq,start_ms,end_ms,pending FROM live_windows WHERE session_id=? AND state IN ('open','closing') ORDER BY start_ms",(session_id,))]
            media_end=live.get(session_id)["media_uploaded_until_ms"]
            for window in windows:
                if window["pending"]:
                    live.expire_window(session_id,window["window_seq"],"stop_deadline")
                end=min(window["end_ms"],media_end)
                if end<=window["start_ms"]:
                    partial=True
                    continue
                short=end<window["end_ms"]
                result=live.close_window(session_id,window["window_seq"],partial=short,
                                         end_ms=end if short else None,
                                         reason="stop_deadline" if window["pending"] else None)
                partial |= short or result.get("state") in ("closing","waiting_media")
            return live.stop(session_id, partial)
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc

    @app.delete("/api/live/sessions/{session_id}", status_code=204)
    def delete(session_id: str):
        try:
            live.delete(session_id)
        except LiveNotFound as exc:
            raise HTTPException(404, "Không tìm thấy phiên live.") from exc
        except LiveConflict as exc:
            raise HTTPException(409, str(exc)) from exc

    return live
