from __future__ import annotations

from datetime import datetime
from fractions import Fraction
from functools import lru_cache

from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from footage_search.demo_runtime import demo_activity, register_demo_runtime
from footage_search.models import ModelError, Ollama
from footage_search.retrieval import RetrievalUnavailable, SearchOptions
from footage_search.roi import SearchRegion, StaleRegion
from footage_search.search import parse_date, search
from footage_search.request_scope import read_request
from footage_search.storage import Store
from footage_search.visuals import TRACK_GAP_MS, playback_track, snapshot, track_frame_qualities, track_intervals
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
    source_types: list[Literal["upload", "live"]] | None = None
    source_keys: list[str] | None = None
    roi: SearchRegion | None = None


def create_app(root=None, engine=None, worker=True, embedder=None, *,
               live_backend=None, live_store=None, live_detector=None, live_clock=None,
               live_scheduler=None, live_model_gate=None):
    model = engine if engine is not None else Ollama()
    searches = {}
    search_lock = Lock()

    @lru_cache(maxsize=64)
    def parsed_appearance(url, model_name, text):
        # Only cache deterministic model output within this app. Time, selected
        # sources and frozen evidence versions are resolved anew on each search.
        return tuple(model.parse(text))

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(Path(root or os.environ.get("FOOTAGE_ROOT", "data/local")))
        worker_state = None
        if worker and os.environ.get("LIVE_ROLE", "local").lower() != "cloud":
            stopped, thread = start_worker(app.state.store, model)
            worker_state = (stopped, thread)
        try:
            yield
        finally:
            for pipeline in getattr(app.state, "live_pipelines", {}).values():
                try:
                    pipeline.stop(timeout=3)
                except Exception:
                    pass
            capture=getattr(app.state,"live_capture",None)
            if capture is not None:
                capture.shutdown()
            scheduler=getattr(app.state,"live_caption_scheduler",None)
            if scheduler is not None:
                scheduler.close(timeout=10)
            if worker_state is not None:
                stopped, thread = worker_state
                stopped.set()
                thread.join(timeout=3)

    app = FastAPI(title="Tra cứu video", lifespan=lifespan)
    register_demo_runtime(app)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", response_class=HTMLResponse)
    def homepage():
        page = (STATIC / "index.html").read_text(encoding="utf-8")
        for name in ("style.css", "app.js", "landing.css", "landing.js", "roi.js", "result-timeline.js", "live-thumbnails.js"):
            if not (STATIC / name).is_file():
                continue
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

    def upload_library_rows():
        rows=[]
        for clip in app.state.store.clips():
            rows.append({"source_key":f"upload:{clip['clip_id']}","source_type":"upload",
                         "clip_id":clip["clip_id"],"area":clip["area"],"camera":clip["camera"],
                         "camera_name":clip.get("camera_name"),"label":clip["label"],
                         "recorded_at":clip["recorded_at"],"status":clip["status"],
                         "origin":"upload","published_run":clip.get("published_run"),
                         "duration_ms":clip.get("duration_ms")})
        return rows

    def live_catalog(capture):
        # Independent reads over the tunnel. Freeze still happens before parsing.
        with ThreadPoolExecutor(max_workers=1) as pool:
            health = pool.submit(capture.health)
            return capture.list(), health.result()

    @app.get("/api/library")
    def library():
        uploads=upload_library_rows()
        items=list(uploads)
        capture=getattr(app.state,"live_capture",None)
        if capture is None:
            configured=bool(os.environ.get("LIVE_BACKEND_URL"))
            live_availability={"configured":configured,"available":False,
                "error":getattr(app.state,"live_unavailable_reason",None) or
                        (None if configured else "LIVE_BACKEND_URL is not configured"),
                "error_code":"spool_unavailable" if getattr(app.state,"live_unavailable_reason",None) else
                             (None if configured else "not_configured")}
            live_rows=[]
        else:
            try:
                live_rows, health = live_catalog(capture)
                live_availability={"configured":bool(health.get("configured",True)),
                    "available":bool(health.get("available",False)),"error":health.get("error"),
                    "error_code":health.get("diagnostic_code",health.get("error_code"))}
            except Exception as exc:
                live_rows=[]
                live_availability={"configured":True,"available":False,
                                   "error":str(exc),"error_code":"backend_error"}
        for row in live_rows:
            session_id=row.get("session_id")
            if not session_id: continue
            items.append({"source_key":f"live:{session_id}","source_type":"live",
                "session_id":session_id,"area":row.get("area"),"camera":row.get("camera"),
                "camera_name":row.get("camera_name"),"label":row.get("label") or row.get("camera_name") or "Live",
                "recorded_at":row.get("recorded_at"),"started_at":row.get("started_at"),"status":row.get("status"),
                "origin":"live","live_state":row.get("status"),
                "available_until_ms":row.get("media_uploaded_until_ms",row.get("published_through_ms",0)),
                "published_through_ms":row.get("published_through_ms",0),"version":row.get("version",0)})
        warnings=(["Live backend chưa khả dụng; chỉ metadata đã cache được liệt kê."]
                  if capture is not None and not live_availability["available"] else [])
        return {"items":items,"availability":{"upload":{"available":True},"live":live_availability},
                "warnings":warnings}

    def _selected_types(value):
        if value is None: return ["upload","live"]
        result=list(dict.fromkeys(value))
        if not result: raise HTTPException(422,"Chọn ít nhất một loại nguồn.")
        return result

    def _time_in_scope(recorded_at, duration_ms, start, end):
        recorded=parse_date(recorded_at)
        # Keep unknown recording timestamps in scope so the source can report
        # missing_time coverage; session-created time is not a recording time.
        if (start or end) and recorded is None: return True
        if recorded is None: return True
        from datetime import timedelta
        finished=recorded+timedelta(milliseconds=max(0,int(duration_ms or 0)))
        return not ((start and finished < start) or (end and recorded > end))

    @app.post("/api/search")
    def find(request: SearchRequest):
        if not request.query.strip():
            raise HTTPException(422,"Hãy nhập yêu cầu tra cứu.")
        request_started=monotonic()
        progress_id=request.progress_id
        if progress_id is not None:
            with search_lock:
                if progress_id in searches: raise HTTPException(409,"Mã tiến độ đang được sử dụng.")
                searches[progress_id]={"percent":0,"stage":"scope"}
        try:
            start,end=parse_date(request.start),parse_date(request.end)
            if start and end and start>end: raise ValueError("Giờ kết thúc cần bằng hoặc sau giờ bắt đầu.")
            source_types=_selected_types(request.source_types)
            keys=set(request.source_keys or [])
            if any((":" not in key or key.split(":",1)[0] not in ("upload","live")) for key in keys):
                raise ValueError("source_keys cần dùng tiền tố upload: hoặc live:.")
            if keys:
                selected_types={key.split(":",1)[0] for key in keys}
                if not selected_types.issubset(source_types):
                    raise ValueError("source_keys không thuộc source_types đã chọn.")
            # A legacy bare clip_id always denotes an upload, even if a live session
            # happens to use the same identifier.
            if request.clip_id and not request.source_keys:
                source_types=[kind for kind in source_types if kind=="upload"]
                keys={f"upload:{request.clip_id}"}
            live_requested="live" in source_types and (not keys or any(k.startswith("live:") for k in keys))
            upload_rows=upload_library_rows() if "upload" in source_types else []
            upload_selected=[row for row in upload_rows if
                (not keys or row["source_key"] in keys)]
            if request.roi is not None:
                if (live_requested or len(keys) != 1 or
                        (request.source_types and "live" in request.source_types) or
                        (request.clip_id and f"upload:{request.clip_id}" not in keys)):
                    raise ValueError("Hãy chọn đúng một video đã nạp để khoanh vùng.")
                request.roi.check_clip(upload_selected)
                selected = upload_selected[0]
                if ((request.area and selected["area"] != request.area.strip()) or
                        (request.camera and selected["camera"] != request.camera)):
                    raise ValueError("Video được khoanh vùng không thuộc khu vực hoặc camera đã chọn.")

            capture=getattr(app.state,"live_capture",None)
            live_selected=[]
            live_availability={"configured":False,"available":False,"error":"Live backend is not configured.","error_code":"not_configured"}
            if live_requested and capture is not None:
                try:
                    catalog, health = live_catalog(capture)
                    live_availability={"configured":bool(health.get("configured",True)),
                        "available":bool(health.get("available",False)),"error":health.get("error"),
                        "error_code":health.get("diagnostic_code",health.get("error_code"))}
                    live_selected=[row for row in catalog if
                        (not keys or f"live:{row.get('session_id')}" in keys) and
                        (not request.area or row.get("area")==request.area.strip()) and
                        (not request.camera or row.get("camera")==request.camera) and
                        _time_in_scope(row.get("recorded_at"),row.get("published_through_ms",0),start,end)]
                except Exception as exc:
                    live_availability={"configured":True,"available":False,"error":str(exc),"error_code":"backend_error"}
            if live_requested and not live_availability["available"]:
                coverage={"incomplete_sources":["live"],"source_coverage":{
                    "live":{"available":False,"selected":len(live_selected),"searched":0,
                            "state":"unavailable","error":live_availability["error"],
                            "error_code":live_availability["error_code"]},
                    "upload":{"available":True,"selected":len(upload_selected),"searched":0,"state":"pending"}}}
                if not upload_selected:
                    raise HTTPException(503,{"source":"live","message":live_availability["error"] or "Live backend unavailable",
                                             "coverage":coverage,"incomplete_sources":["live"]})

            # Pin every selected live session in one cloud read before query parsing.
            snapshots={}
            if live_requested and live_availability["available"] and live_selected:
                try:
                    frozen=capture.freeze([row["session_id"] for row in live_selected])
                    snapshots=frozen.get("snapshots",{})
                    missing=set(frozen.get("missing_session_ids",[]))
                    if missing:
                        for row in live_selected:
                            if row["session_id"] in missing:
                                row["snapshot_error"]="Session disappeared before snapshot."
                    if len(snapshots)!=len(live_selected):
                        live_availability={**live_availability,"available":False,
                                           "error":"Một số phiên live không thể đóng băng snapshot.","error_code":"snapshot_incomplete"}
                except Exception as exc:
                    live_availability={"configured":True,"available":False,
                                       "error":str(exc),"error_code":getattr(exc,"kind","backend_error")}

            query=request.query.strip()
            spoken_scope=None
            if request.interpret:
                combined=[{**row,"clip_id":row["source_key"]} for row in upload_rows]
                combined.extend({**row,"clip_id":f"live:{row['session_id']}"} for row in live_selected)
                query,spoken_sources,spoken_start,spoken_end=read_request(
                    query,combined,parse_date(request.local_time) or datetime.now().astimezone())
                spoken_scope=spoken_sources
                if spoken_sources is not None:
                    normalized={value if value.startswith(("upload:","live:")) else f"upload:{value}"
                                for value in spoken_sources}
                    keys=(keys & normalized) if keys else normalized
                    if not keys:
                        raise ValueError("Nguồn trong câu không giao với bộ lọc đã chọn.")
                    upload_selected=[row for row in upload_selected if row["source_key"] in keys]
                    live_selected=[row for row in live_selected if f"live:{row['session_id']}" in keys]
                    live_selected=[row for row in live_selected if
                        (not request.area or row.get("area")==request.area.strip()) and
                        (not request.camera or row.get("camera")==request.camera) and
                        _time_in_scope(row.get("recorded_at"),row.get("published_through_ms",0),start,end)]
                    if not upload_selected and not live_selected:
                        raise ValueError("Nguồn trong câu không giao với bộ lọc đã chọn.")
                    constrained=[row for row in upload_selected+live_selected
                        if (not request.area or row.get("area")==request.area.strip()) and
                           (not request.camera or row.get("camera")==request.camera)]
                    if not constrained:
                        raise ValueError("Nguồn trong câu không giao với bộ lọc đã chọn.")
                    live_requested=live_requested and bool(live_selected)
                start=max(filter(None,(start,spoken_start)),default=None)
                end=min(filter(None,(end,spoken_end)),default=None)
                if start and end and start>end: raise ValueError("Giờ trong yêu cầu không giao với bộ lọc đang chọn.")
            if not upload_selected and not live_selected:
                empty={"available":True,"selected":0,"searched":0,"state":"empty"}
                empty_sources={kind:empty for kind in source_types}
                empty_result={"criteria":[],"results":[],"coverage":{"source_coverage":{
                        **empty_sources},
                        "incomplete_sources":[],"selected":0,"searched":0},
                        "source_coverage":empty_sources,
                        "incomplete_sources":[],"as_of_versions":{},"warnings":[],"unknown":False,
                        "elapsed_ms":round((monotonic()-request_started)*1000)}
                if progress_id is not None:
                    with search_lock: searches.pop(progress_id,None)
                return empty_result
            if progress_id is not None:
                with search_lock: searches[progress_id]={"percent":20,"stage":"parse"}
            parse_started = monotonic()
            criteria = (list(parsed_appearance(model.url, model.text_model, query))
                        if type(model) is Ollama else model.parse(query))
            parse_finished = monotonic()
            timings = {"scope": round((parse_started-request_started)*1000),
                       "parse": round((parse_finished-parse_started)*1000)}
            if not criteria:
                raise ValueError("Hãy mô tả đặc điểm nhìn thấy tại một thời điểm.")
            options=SearchOptions(method=request.method or os.environ.get("FOOTAGE_SEARCH_METHOD","bm25"),
                representation=request.representation,dense_language=request.dense_language,
                shortlist_limit=request.shortlist_limit,verify_limit=request.verify_limit,debug=request.debug)
            results=[]; source_coverage={}; as_of_versions={}; incomplete=[]; warnings=[]; unknown=False
            archive_result=None
            live_failure_error=None
            if "upload" in source_types:
                class UploadScope:
                    root=app.state.store.root
                    def clips(self):
                        return [{**clip,"duration_ms":clip.get("duration_ms",0),"coverage":clip.get("coverage") or "full"}
                                for clip in app.state.store.clips() if any(x["clip_id"]==clip["clip_id"] for x in upload_selected)]
                    def observations(self,run_id): return app.state.store.observations(run_id)
                    def connect(self): return app.state.store.connect()
                if upload_selected:
                    if progress_id is not None:
                        with search_lock: searches[progress_id]={"percent":35,"stage":"retrieve"}
                    upload_started = monotonic()
                    archive=search(UploadScope(),model,query,(request.area or "").strip() or None,
                        request.camera,None,start,end,options=options,embedder=embedder,criteria=criteria,
                        roi=request.roi)
                    archive_result=archive
                    timings["upload"] = round((monotonic()-upload_started)*1000)
                    for row in archive["results"]:
                        row["source_key"]=f"upload:{row['clip_id']}"; row["source_type"]="upload"
                        row["evidence_url"]=row.get("thumbnail_url")
                    results.extend(archive["results"]); unknown|=archive["unknown"]
                    source_coverage["upload"]={"available":True,"selected":archive["coverage"]["selected"],
                        "searched":archive["coverage"]["searched"],"state":"complete" if not archive["unknown"] else "partial",
                        **archive["coverage"]}
                else:
                    source_coverage["upload"]={"available":True,"selected":0,"searched":0,"state":"empty"}
            if live_requested:
                if not live_availability["available"]:
                    if "live" not in incomplete: incomplete.append("live")
                    source_coverage["live"]={"available":False,"selected":len(live_selected),"searched":0,
                        "state":"unavailable","error":live_availability["error"],"error_code":live_availability["error_code"]}
                    warnings.append(live_availability["error"] or "Live backend unavailable."); unknown=True
                else:
                    live_scanned=0; live_partial=False; live_uncertain=False
                    live_started = monotonic()
                    for index, item in enumerate(live_selected):
                        if progress_id is not None:
                            with search_lock:
                                searches[progress_id]={"percent":55+40*index//len(live_selected),
                                                       "stage":"live","camera":item.get("camera")}
                        session_id=item["session_id"]; token=snapshots.get(session_id)
                        if not token:
                            live_partial=True; live_failure_error="Live snapshot is unavailable."
                            key=f"live:{session_id}"; incomplete.append(key)
                            source_coverage[key]={"available":False,"selected":1,"searched":0,
                                "state":"unavailable","error":live_failure_error,"error_code":"snapshot_missing"}
                            continue
                        key=f"live:{session_id}"
                        as_of_versions[key]=token["as_of_version"]
                        try:
                            body={"query":query,"criteria":criteria,"snapshot_version":token["as_of_version"],
                                "tracking_snapshots":token.get("tracking_generations",{}),
                                "tracking_anchors":token.get("tracking_anchors",{}),
                                "method":options.method,"representation":options.representation,
                                "dense_language":options.dense_language,"shortlist_limit":options.shortlist_limit,
                                "verify_limit":options.verify_limit,"debug":options.debug,
                                "area":request.area,"camera":request.camera,
                                "start":start.isoformat() if start else None,"end":end.isoformat() if end else None,
                                "as_of_ms":token["as_of_ms"]}
                            branch=capture.search_live(session_id,body); live_scanned+=branch.get("coverage",{}).get("searched",0)
                            uncertain=bool(branch.get("unknown") or branch.get("coverage",{}).get("partial"))
                            live_uncertain|=uncertain
                            unknown|=uncertain
                            counts = branch.get("trace", {}).get("counts", {})
                            waiting = item.get("status") in {"recording", "running", "finalizing"} and (
                                token["as_of_ms"] == 0 or not branch.get("coverage", {}).get("searched"))
                            unknown |= waiting
                            source_coverage[key]={"available":True,"selected":branch.get("coverage",{}).get("selected",0),
                                "searched":branch.get("coverage",{}).get("searched",0),
                                "counts":{name:counts[name] for name in ("observations_scoped","shortlist","garment_image_calls")
                                          if name in counts},
                                "state":"waiting_for_evidence" if waiting else ("partial" if uncertain else "complete"),
                                "unknown":uncertain or waiting,
                                "as_of_version":token["as_of_version"],"as_of_ms":token["as_of_ms"]}
                            for result in branch.get("results",[]):
                                result["source_key"]=key; result["source_type"]="live"
                                result.setdefault("evidence_url",f"/api/live/sessions/{session_id}/evidence/{result['evidence_id']}?version={token['as_of_version']}")
                                result.setdefault("segment",{"url":result.get("media_url"),"start_ms":None,"end_ms":None,"seek_ms":result.get("offset_ms")})
                            results.extend(branch.get("results",[]))
                        except Exception as exc:
                            live_partial=True; incomplete.append(key)
                            live_failure_error=str(exc)
                            source_coverage[key]={"available":False,"selected":1,"searched":0,
                                "state":"unavailable","error":str(exc),
                                "error_code":getattr(exc,"kind","backend_error"),
                                "as_of_version":token["as_of_version"],"as_of_ms":token["as_of_ms"]}
                            warnings.append(f"Live session {session_id}: {exc}")
                    if live_selected:
                        timings["live"] = round((monotonic()-live_started)*1000)
                    if live_partial:
                        unknown=True
                        if "live" not in incomplete: incomplete.append("live")
                    source_coverage["live"]={"available":not live_partial,"selected":len(live_selected),"searched":live_scanned,
                        "state":"unavailable" if live_partial else ("partial" if live_uncertain else ("complete" if live_scanned else "empty"))}
            if live_requested and live_failure_error and not upload_selected:
                detail={"source":"live","message":live_failure_error,
                        "coverage":{"source_coverage":source_coverage,
                                    "incomplete_sources":["live"]},"incomplete_sources":["live"]}
                raise HTTPException(503,detail)
            results.sort(key=lambda row:(-Fraction(row.get("matched_count",0),(row.get("condition_count",1) or 1)),
                sum(c.get("status")=="mismatch" for c in row.get("conditions",[])),row.get("camera", ""),
                row.get("source_key",row.get("clip_id","")),row.get("offset_ms",0),row.get("evidence_id","")))
            incomplete=list(dict.fromkeys(incomplete))
            # Keep the established archive response fields intact. When no live
            # backend is configured, availability is surfaced at the federation
            # level while the old archive coverage schema remains readable.
            coverage=dict(archive_result["coverage"] if archive_result else {})
            if live_requested and live_availability.get("error_code")!="not_configured":
                coverage.update(source_coverage=source_coverage,incomplete_sources=incomplete,
                    selected=sum(source_coverage.get(kind,{}).get("selected",0) for kind in ("upload","live")),
                    searched=sum(source_coverage.get(kind,{}).get("searched",0) for kind in ("upload","live")))
            output=dict(archive_result or {})
            output["timings_ms"] = timings
            output.update({"criteria":[label for label,_ in criteria],"results":results,"coverage":coverage,
                "source_coverage":source_coverage,"incomplete_sources":list(dict.fromkeys(incomplete)),
                "as_of_versions":as_of_versions,"warnings":warnings,"unknown":unknown,
                "elapsed_ms":round((monotonic()-request_started)*1000)})
            if archive_result:
                output["trace_id"]=archive_result.get("trace_id"); output["trace"]=archive_result.get("trace")
                output["scope"]=dict(archive_result.get("scope",{}))
                if spoken_scope is not None:
                    output["scope"]={"area":request.area,"camera":request.camera,"clip_id":request.clip_id,
                        "start":start.isoformat() if start else None,"end":end.isoformat() if end else None,
                        "sources":[{"area":row["area"],"camera":row["camera"],"clip_id":row["clip_id"]}
                                   for row in UploadScope().clips()]}
                    scope_rows=[row for row in UploadScope().clips()]
                    if request.area is None and len({row["area"] for row in scope_rows})==1:
                        output["scope"]["area"]=scope_rows[0]["area"]
                    if request.camera is None and len({row["camera"] for row in scope_rows})==1:
                        output["scope"]["camera"]=scope_rows[0]["camera"]
            else:
                output["scope"]={"area":request.area,"camera":request.camera,"clip_id":request.clip_id,
                    "start":start.isoformat() if start else None,"end":end.isoformat() if end else None}
            scope_rows=[{"source_key":row["source_key"],"source_type":"upload","area":row["area"],
                         "camera":row["camera"],"clip_id":row["clip_id"]} for row in upload_selected]
            scope_rows.extend({"source_key":f"live:{row['session_id']}","source_type":"live",
                               "area":row.get("area"),"camera":row.get("camera"),"clip_id":row["session_id"]}
                              for row in live_selected)
            output["scope"]["source_keys"]=[row["source_key"] for row in scope_rows]
            if request.roi is not None:
                output["scope"]["roi"] = archive_result["scope"]["roi"]
                output["scope"]["clip_id"] = upload_selected[0]["clip_id"]
            existing_sources=output["scope"].get("sources")
            if existing_sources is None:
                output["scope"]["sources"]=[{"area":row["area"],"camera":row["camera"],
                    "clip_id":row["clip_id"],"source_key":row["source_key"],"source_type":"upload"}
                    for row in upload_selected]
            else:
                for row in existing_sources:
                    row["source_key"]=f"upload:{row['clip_id']}"; row["source_type"]="upload"
            output["scope"]["sources"].extend(row for row in scope_rows if row["source_type"]=="live")
            if progress_id is not None:
                with search_lock: searches.pop(progress_id,None)
            return output
        except HTTPException:
            if progress_id is not None:
                with search_lock: searches.pop(progress_id,None)
            raise
        except ValueError as exc:
            if progress_id is not None:
                with search_lock: searches.pop(progress_id,None)
            raise HTTPException(409 if isinstance(exc, StaleRegion) else 422, str(exc)) from exc
        except (ModelError,RetrievalUnavailable) as exc:
            if progress_id is not None:
                with search_lock: searches.pop(progress_id,None)
            raise HTTPException(503,str(exc)) from exc

    @app.post("/api/clips", status_code=202)
    def upload(file: UploadFile = File(...), area: str = Form(...), camera: str = Form(...),
               recorded_at: str = Form(""), camera_name: str = Form("")):
        with demo_activity(app):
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

    @app.delete("/api/clips/{clip_id}", status_code=204)
    def delete_clip(clip_id: str):
        with demo_activity(app):
            try:
                app.state.store.delete_clip(clip_id)
            except KeyError as exc:
                raise HTTPException(404, "Không tìm thấy video.") from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
            except OSError as exc:
                raise HTTPException(500, "Không xóa được tệp video. Kiểm tra quyền truy cập rồi thử lại.") from exc

    @app.post("/api/clips/{clip_id}/retry", status_code=202)
    def retry(clip_id: str):
        with demo_activity(app):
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
        frame_qualities = track_frame_qualities(directory)
        return {"track_id": track_id, "samples": samples, "intervals": track_intervals(samples),
                "max_gap_ms": TRACK_GAP_MS, "linked": False, "frames": [
            {**frame, "box": boxes.get(frame["offset_ms"]),
             "url": f"/media/scene/{run_id}/{frame['evidence_id']}",
             "preview_url": f"/media/evidence/{run_id}/{frame['evidence_id']}"}
            for frame in frames
            if frame["evidence_id"] == evidence_id or (
                frame["offset_ms"] in boxes and not frame_qualities.get(
                    (track_id, frame["offset_ms"]), {}).get("overlap_ambiguous", False))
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
    def clip_preview(clip_id: str, run: str | None = None):
        store = app.state.store
        row = store.clip_visual(clip_id)
        if row is None:
            raise HTTPException(404, "Không tìm thấy clip.")
        if run is not None and run != (row["published_run"] or ""):
            raise HTTPException(409, "Video đã thay đổi. Hãy tải lại ảnh và vẽ lại vùng tìm kiếm.")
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

    live_role = os.environ.get("LIVE_ROLE", "local").lower()
    live_root = Path(os.environ.get("LIVE_ROOT", str(Path(root or os.environ.get("FOOTAGE_ROOT", "data/local")) / "live")))
    if live_role == "cloud" or live_store is not None:
        from footage_search.live.routes import register_cloud_routes
        live_model=model
        if engine is None and live_role == "cloud":
            from footage_search.live.model import LiveOllama
            live_model=LiveOllama()
        register_cloud_routes(app, live_model, live_root, store=live_store, clock=live_clock,
                              scheduler=live_scheduler, model_gate=live_model_gate)
    else:
        backend_url = live_backend or os.environ.get("LIVE_BACKEND_URL")
        if backend_url:
            from footage_search.live.local import LiveRemote, register_local_routes
            remote = backend_url if isinstance(backend_url, LiveRemote) else LiveRemote(
                str(backend_url), os.environ.get("LIVE_BACKEND_TOKEN"))
            detector_factory = (lambda: live_detector) if live_detector is not None else None
            try:
                register_local_routes(app, live_root / "spool", remote,
                                      detector_factory=detector_factory, clock=live_clock or __import__("time").monotonic)
            except OSError as exc:
                app.state.live_unavailable_reason = f"Live spool initialization failed: {exc}"
                @app.get("/api/live/config")
                def live_config_spool_unavailable():
                    return {"enabled":True,"role":"local","available":False,
                            "error":"Không khởi tạo được vùng lưu tạm live; chế độ nạp file vẫn khả dụng."}
        else:
            @app.get("/api/live/config")
            def live_config_disabled():
                return {"enabled":False,"role":"local","available":False,
                        "reason":"LIVE_BACKEND_URL is not configured"}

    return app


app = create_app()
