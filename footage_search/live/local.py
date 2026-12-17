"""Mac-side live capture spool, FFmpeg segment publication, and frame analysis."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import socket
import threading
import urllib.error
import urllib.request
from time import monotonic
from uuid import uuid4
import shutil
from fastapi import HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from footage_search.demo_runtime import demo_activity
from .media import MediaError, PersistentSegmenter


class RemoteError(RuntimeError):
    def __init__(self, message, status_code=503, kind="backend_error"):
        super().__init__(message)
        self.status_code=status_code
        self.kind=kind


class RemotePayload(bytes):
    def __new__(cls,data,content_type,status_code=200,headers=None):
        value=super().__new__(cls,data)
        value.content_type=content_type
        value.status_code=status_code
        value.headers=headers or {}
        return value


class LiveRemote:
    def __init__(self, base_url: str, token: str | None = None, timeout: float = 8):
        self.base_url = base_url.rstrip("/")
        self.token, self.timeout = token, timeout

    def open_video(self, path, headers=None):
        """Open a media response without reading the whole recording into Mac RAM."""
        forwarded = dict(headers or {})
        if self.token:
            forwarded["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(self.base_url + path, headers=forwarded)
        try:
            response = urllib.request.urlopen(request,
                timeout=float(os.environ.get("LIVE_VIDEO_TIMEOUT_SECONDS", "120")))
        except urllib.error.HTTPError as exc:
            detail = exc.read(4096).decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail).get("detail", detail)
            except ValueError:
                pass
            error = RemoteError(str(detail) or f"Live video HTTP {exc.code}", exc.code, "backend_http_error")
            error.headers = {key: exc.headers[key] for key in ("Content-Range", "Accept-Ranges") if key in exc.headers}
            exc.close()
            raise error from exc
        except (urllib.error.URLError, OSError) as exc:
            raise RemoteError("Cannot connect to the live video backend.", 503, "transport_error") from exc
        if response.headers.get_content_type() != "video/mp4":
            response.close()
            raise RemoteError("Live video backend returned an invalid media response.", 503, "invalid_media")
        return response

    def request(self, method, path, data=None, content_type="application/json", headers=None, *, timeout=None):
        payload = data
        if content_type == "application/json" and data is not None:
            payload = data if isinstance(data,bytes) else json.dumps(data).encode()
        request_headers = {"Content-Type": content_type}
        if self.token:
            request_headers["Authorization"] = f"Bearer {self.token}"
        request_headers.update(headers or {})
        request = urllib.request.Request(self.base_url + path, data=payload,
                                         method=method, headers=request_headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
                body = response.read()
                response_headers={name:response.headers[name] for name in
                                  ("Content-Range","Accept-Ranges","Content-Length","Last-Modified","ETag")
                                  if name in response.headers}
                return json.loads(body) if body and response.headers.get_content_type() == "application/json" else RemotePayload(
                    body,response.headers.get_content_type(),response.status,response_headers)
        except urllib.error.HTTPError as exc:
            try:
                detail=json.loads(exc.read()).get("detail")
            except Exception:
                detail=None
            raise RemoteError(detail or f"live backend HTTP {exc.code}",exc.code,"backend_http_error") from exc
        except urllib.error.URLError as exc:
            reason=exc.reason
            if isinstance(reason,(TimeoutError,socket.timeout)):
                raise RemoteError("Live backend connection timed out.",503,"timeout") from exc
            if isinstance(reason,ConnectionRefusedError):
                raise RemoteError("Live backend connection was refused; check the manual tunnel/service.",503,"connection_refused") from exc
            raise RemoteError("Live backend transport failed.",503,"transport_error") from exc
        except (TimeoutError,socket.timeout) as exc:
            raise RemoteError("Live backend connection timed out.",503,"timeout") from exc
        except OSError as exc:
            if isinstance(exc,ConnectionRefusedError):
                raise RemoteError("Live backend connection was refused; check the manual tunnel/service.",503,"connection_refused") from exc
            raise RemoteError("Live backend transport failed.",503,"transport_error") from exc


class LocalCapture:
    def __init__(self, root: Path, remote: LiveRemote, *, max_bytes=1_000_000_000,
                 min_free_bytes=None,disk_usage=None):
        self.root, self.remote, self.max_bytes = Path(root), remote, max_bytes
        self.min_free_bytes=int(min_free_bytes if min_free_bytes is not None else os.environ.get("LIVE_MIN_FREE_BYTES","536870912"))
        self.disk_usage=disk_usage or shutil.disk_usage
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.sessions: dict[str, dict] = {}
        self.recovered_metadata: dict[str, dict] = {}
        self._metadata_loaded=False

    @property
    def catalog_cache_path(self):
        return self.root/"catalog-cache.json"

    def _load_catalog_cache(self):
        try:
            rows=json.loads(self.catalog_cache_path.read_text(encoding="utf-8"))
            return rows if isinstance(rows,list) else []
        except (OSError,ValueError):
            return []

    def _save_catalog_cache(self,rows):
        fields=("session_id","area","camera","camera_name","label","recorded_at","status",
                "started_at","stopped_at","published_through_ms","media_uploaded_until_ms","version")
        safe=[{key:row.get(key) for key in fields if key in row} for row in rows]
        temporary=self.catalog_cache_path.with_suffix(".tmp")
        try:
            with temporary.open("w",encoding="utf-8") as output:
                json.dump(safe,output,ensure_ascii=False)
                output.flush(); os.fsync(output.fileno())
            temporary.replace(self.catalog_cache_path)
        except OSError:
            temporary.unlink(missing_ok=True)

    def _recover_spools(self):
        """Read session metadata on explicit catalog access; never replay spool media."""
        if self._metadata_loaded:
            return
        self._metadata_loaded=True
        for directory in self.root.iterdir():
            meta=directory/"session.json"
            if not directory.is_dir() or not meta.is_file():
                continue

            try:
                session=json.loads(meta.read_text(encoding="utf-8"))
                session_id=session["session_id"]
                # A persisted 'recording' value is only last-known metadata. This
                # process has no active camera capture until an explicit recovery flow.
                session={**session,"last_known_status":session.get("status"),
                         "status":"interrupted_partial" if session.get("status")=="recording" else session.get("status")}
                self.recovered_metadata[session_id]={**session,"session_id":session_id,
                    "status":"interrupted_partial",
                    "local_error":"Local app restarted; capture requires explicit recovery."}
            except Exception:
                # Keep unknown/corrupt spool contents for manual recovery; never delete them.
                continue

    def free_bytes(self):
        usage=self.disk_usage(self.root)
        return int(getattr(usage,"free",usage))

    def list(self):
        self._recover_spools()
        try:
            remote=self.remote.request("GET","/api/live/sessions",timeout=2)
            self._save_catalog_cache(remote)
        except RemoteError:
            remote=self._load_catalog_cache()
        for row in remote:
            if row.get("session_id") in self.recovered_metadata and row.get("status")=="recording":
                row["last_known_status"]="recording"
                row["status"]="interrupted_partial"
        local=[]
        local.extend(self.recovered_metadata.values())
        for session_id,state in self.sessions.items():
            if state["status"] in ("interrupted","spool_full","cloud_quota"):
                local.append({**state.get("session",{}),"session_id":session_id,
                              "status":"interrupted_partial","local_spool_bytes":state["spool_bytes"],
                              "local_error":state["error"]})
        known={row["session_id"] for row in remote}
        return remote+[row for row in local if row["session_id"] not in known]

    def health(self):
        try:
            config=self.remote.request("GET","/api/live/config",timeout=2)
            if int(config.get("protocol_version",0))<2:
                return {"enabled":True,"configured":True,"available":False,
                        "error":"Live backend cần được cập nhật để hỗ trợ frozen search snapshots.",
                        "diagnostic_code":"backend_upgrade_required",
                        "protocol_version":config.get("protocol_version")}
            available=bool(config.get("available",
                int(config.get("free_bytes",config.get("min_free_bytes",0))) >=
                int(config.get("min_free_bytes",0))))
            return {**config,"configured":True,"available":available,
                    "diagnostic_code":None if available else "cloud_storage_reserve_reached"}
        except RemoteError as exc:
            return {"enabled":True,"configured":True,"available":False,
                    "error":("Live backend endpoint/config chưa được cài; cần cập nhật backend."
                             if exc.status_code==404 else str(exc)),
                    "diagnostic_code":"backend_upgrade_required" if exc.status_code==404 else exc.kind,
                    "error_code":getattr(exc,"status_code",503)}

    def freeze(self,session_ids):
        return self.remote.request("POST","/internal/live/snapshots",{"session_ids":list(session_ids)})

    def search_live(self,session_id,body):
        # Image verification may require multiple bounded VLM calls. Keep the
        # short default for health/control requests, not the search itself.
        if type(self.remote) is LiveRemote:
            return self.remote.request("POST",f"/api/live/sessions/{session_id}/search",body,
                                       timeout=float(os.environ.get("LIVE_SEARCH_TIMEOUT_SECONDS","180")))
        return self.remote.request("POST",f"/api/live/sessions/{session_id}/search",body)

    def forget(self,session_id):
        state=self.sessions.pop(session_id,None)
        if state:
            state["segmenter"].abort()
            shutil.rmtree(state["dir"],ignore_errors=True)
        recovered=self.recovered_metadata.pop(session_id,None)
        if recovered is not None:
            # Called only after the cloud confirms DELETE. For a prior-process
            # spool there is no in-memory state, so validate its exact identity
            # before removing that one session directory.
            directory=(self.root/session_id).resolve()
            if directory.parent==self.root.resolve():
                try:
                    metadata=json.loads((directory/"session.json").read_text(encoding="utf-8"))
                except (OSError,ValueError):
                    metadata={}
                if metadata.get("session_id")==session_id:
                    shutil.rmtree(directory,ignore_errors=True)
        cached=[row for row in self._load_catalog_cache() if row.get("session_id")!=session_id]
        self._save_catalog_cache(cached)

    def shutdown(self):
        """Best-effort bounded close; keep every unacknowledged raw spool on disk."""
        for session_id,state in list(self.sessions.items()):
            if state["status"] not in ("recording","interrupted","spool_full","cloud_quota","error","finalizing"):
                continue
            try:
                self.stop(session_id)
            except (KeyError,RemoteError,MediaError,OSError):
                state["status"]="stopped_partial"

    def create(self, body):
        session = self.remote.request("POST", "/api/live/sessions", body)
        session_id = session["session_id"]
        directory = self.root / session_id
        directory.mkdir(parents=True, exist_ok=False)
        (directory/"session.json").write_text(json.dumps(session),encoding="utf-8")
        segmenter = PersistentSegmenter(directory / "segments")
        state = {"dir": directory, "segmenter": segmenter, "chunks": {},
                 "spool_bytes": 0, "uploaded": set(), "started": monotonic(),
                 "status": "recording", "error": None, "last_frame_seq": -1,
                 "last_frame_ms": -1, "frames_dropped": 0}
        self.sessions[session_id] = state
        return {**session, "timebase": {"unit":"ms","origin":"media_start"},
                "spool_limit_bytes": self.max_bytes,
                "chunk_url": f"/api/live/sessions/{session_id}/chunks/{{seq}}",
                "frame_url": f"/api/live/sessions/{session_id}/frames"}

    def _state(self, session_id):
        state = self.sessions.get(session_id)
        if not state:
            raise KeyError(session_id)
        return state

    def _upload_closed(self, session_id, state):
        acknowledged=[]
        for segment in state["segmenter"].segments():
            index=segment["seq"]
            if index in state["uploaded"]:
                continue
            payload = segment["path"].read_bytes()
            digest = sha256(payload).hexdigest()
            path = f"/api/live/sessions/{session_id}/segments/{index}?start_ms={segment['start_ms']}&end_ms={segment['end_ms']}"
            self.remote.request("PUT", path, payload, "video/mp4",
                                {"X-Content-SHA256": digest})
            state["uploaded"].add(index)
            acknowledged.append(index)
            segment["path"].unlink(missing_ok=True)
        self._cleanup_acked_chunks(state)
        return acknowledged

    def _cleanup_acked_chunks(self, state):
        # Raw recorder bytes are retained until stop confirms every finalized segment in cloud.
        return

    def chunk(self, session_id, seq, data: bytes, digest: str | None = None):
        state = self._state(session_id)
        actual = sha256(data).hexdigest()
        if digest and digest.lower() != actual:
            raise ValueError("chunk checksum mismatch")
        with self.lock:
            old = state["chunks"].get(seq)
            if old is not None:
                if old != actual:
                    raise MediaError("sequence conflicts with previously spooled chunk")
                acked=self._upload_closed(session_id, state)
                return {"seq":seq,"spooled":True,"cloud_ack_segments":acked,"duplicate":True}
            if seq != len(state["chunks"]):
                raise MediaError(f"expected chunk sequence {len(state['chunks'])}")
            if state["spool_bytes"] + len(data) > self.max_bytes:
                state["status"] = "spool_full"
                raise OSError("live spool is full; stop capture and preserve unacknowledged data")
            usage=self.disk_usage(state["dir"])
            if int(getattr(usage,"free",usage))-len(data)<self.min_free_bytes:
                state["status"]="spool_full"
                state["error"]="Local disk is below the live spool free-space reserve. Stop capture; unacknowledged data is preserved."
                raise OSError(state["error"])
            spool_dir = state["dir"] / "raw"
            spool_dir.mkdir(exist_ok=True)
            path = spool_dir / f"chunk-{seq:08d}.webm"
            temporary = path.with_suffix(".tmp")
            with temporary.open("wb") as output:
                output.write(data); output.flush(); os.fsync(output.fileno())
            temporary.replace(path)
            # The ACK means the ordered raw bytes are durable in the bounded local spool.
            state["chunks"][seq] = actual
            state["spool_bytes"] += len(data)
            try:
                state["segmenter"].append(seq, data, digest=actual)
                acked=self._upload_closed(session_id, state)
            except Exception as exc:
                state["error"] = str(exc)
                if isinstance(exc,RemoteError) and exc.status_code==507:
                    state["status"]="cloud_quota"
                acked=[]
            return {"seq":seq,"spooled":True,"spool_bytes":state["spool_bytes"],
                    "cloud_ack_segments":acked,"error":state["error"],
                    "stop_capture":state["status"] in ("cloud_quota","spool_full")}

    def stop(self, session_id):
        state = self._state(session_id)
        was_interrupted=state["status"] in ("interrupted","spool_full","cloud_quota","error")
        state["status"] = "finalizing"
        try:
            state["segmenter"].finish()
            self._upload_closed(session_id, state)
            timeline = self.remote.request("GET", f"/api/live/sessions/{session_id}/timeline")
            expected = len(state["segmenter"].manifest())
            complete = len(state["uploaded"]) == expected and len(timeline) == expected
            partial=(not complete) or state["status"] == "interrupted"
            result = self.remote.request("POST", f"/api/live/sessions/{session_id}/stop?partial={str(partial or was_interrupted).lower()}", {},
                                         timeout=float(os.environ.get("LIVE_STOP_DEADLINE_SECONDS","15"))+10)
            state["status"] = result.get("status", "stopped_partial")
            if complete:
                shutil.rmtree(state["dir"] / "raw", ignore_errors=True)
                state["spool_bytes"] = 0
            return result
        except Exception as exc:
            state["status"], state["error"] = "stopped_partial", str(exc)
            try:
                return self.remote.request("POST", f"/api/live/sessions/{session_id}/stop?partial=true", {},
                                           timeout=float(os.environ.get("LIVE_STOP_DEADLINE_SECONDS","15"))+10)
            except RemoteError:
                return {"session_id":session_id,"status":"stopped_partial","error":str(exc)}

    def status(self, session_id):
        state = self._state(session_id)
        remote = self.remote.request("GET", f"/api/live/sessions/{session_id}")
        remote["capture"] = {"last_chunk_seq":len(state["chunks"])-1,
                             "recorded_until_ms":state["segmenter"].manifest()[-1]["end_ms"] if state["segmenter"].manifest() else 0}
        remote["local"] = {"spool_bytes":state["spool_bytes"],"spool_limit_bytes":self.max_bytes,
                           "cloud_ack_segments":sorted(state["uploaded"]),"error":state["error"],
                           "dropped_frames":state["frames_dropped"]}
        return remote


def register_local_routes(app, root: Path, remote: LiveRemote, *, capture=None,
                          detector_factory=None, clock=monotonic):
    from .pipeline import FramePipeline

    service = capture or LocalCapture(root,remote,
                                      max_bytes=int(os.environ.get("LIVE_SPOOL_MAX_BYTES","1000000000")),
                                      min_free_bytes=int(os.environ.get("LIVE_MIN_FREE_BYTES","536870912")))
    app.state.live_capture = service
    app.state.live_pipelines = {}
    app.state.live_remote = remote

    @app.get("/api/live/config")
    def config():
        try:
            config=remote.request("GET","/api/live/config")
            if int(config.get("protocol_version",0))<2:
                return {"enabled":True,"role":"local","available":False,
                        "diagnostic_code":"backend_upgrade_required",
                        "error":"Live backend cần được cập nhật để hỗ trợ frozen search snapshots.",
                        "protocol_version":config.get("protocol_version"),
                        "spool_limit_bytes":service.max_bytes}
            capacity_ok=int(config.get("free_bytes",service.min_free_bytes))-int(config.get("min_free_bytes",service.min_free_bytes))>=0
            return {**config,"enabled":True,"role":"local","configured":True,"available":capacity_ok,
                    "diagnostic_code":None if capacity_ok else "cloud_storage_reserve_reached",
                    "chunk_duration_ms":config.get("chunk_duration_ms",2000),
                    "spool_limit_bytes":service.max_bytes,
                    "candidate_rate_per_second":float(os.environ.get("LIVE_CANDIDATE_RATE","2")),
                    "track_refresh_interval_ms":int(os.environ.get("LIVE_TRACK_REFRESH_MS","6000")),
                    "error":None if capacity_ok else "Cloud storage free-space reserve reached; stop live and use upload mode."}
        except RemoteError as exc:
            return {"enabled":True,"role":"local","configured":True,"available":False,
                    "error":("Live backend endpoint/config chưa được cài; cần cập nhật backend."
                             if exc.status_code==404 else str(exc)),
                    "diagnostic_code":"backend_upgrade_required" if exc.status_code==404 else exc.kind,
                    "error_code":exc.status_code,"spool_limit_bytes":service.max_bytes}

    @app.get("/api/live/sessions")
    def list_sessions():
        try:
            return service.list()
        except RemoteError as exc:
            raise HTTPException(exc.status_code,str(exc)) from exc

    @app.post("/api/live/sessions",status_code=201)
    def create(body: dict):
        with demo_activity(app):
            if detector_factory is None:
                weights=Path(os.environ.get("FOOTAGE_DETECTOR","models/yolo11n.pt"))
                try:
                    import ultralytics  # noqa: F401
                except ImportError as exc:
                    raise HTTPException(503,"Live detector is unavailable; upload mode remains available.") from exc
                if not weights.is_file():
                    raise HTTPException(503,f"Live detector weights unavailable: {weights}")
            try:
                session=service.create(body)
                detector=detector_factory() if detector_factory else None
                app.state.live_pipelines[session["session_id"]]=FramePipeline(
                    session["session_id"],remote,detector=detector,clock=clock,
                    candidate_rate=float(os.environ.get("LIVE_CANDIDATE_RATE","2")),
                    candidate_burst=int(os.environ.get("LIVE_CANDIDATE_BURST","1")),
                    refresh_interval_ms=int(os.environ.get("LIVE_TRACK_REFRESH_MS","6000")))
                return session
            except RemoteError as exc:
                raise HTTPException(exc.status_code,"Live backend không khả dụng; tải video vẫn dùng được.") from exc
            except (ValueError,KeyError) as exc:
                raise HTTPException(422,str(exc)) from exc

    @app.put("/api/live/sessions/{session_id}/chunks/{seq}")
    async def chunk(session_id: str,seq:int,request:Request):
        max_chunk=int(os.environ.get("LIVE_MAX_CHUNK_BYTES","32000000"))
        try:
            if int(request.headers.get("content-length","0"))>max_chunk:
                raise HTTPException(413,"Media chunk is too large.")
        except ValueError:
            raise HTTPException(400,"Invalid Content-Length.")
        data=await request.body()
        if len(data)>max_chunk:
            raise HTTPException(413,"Media chunk is too large.")
        try:
            result=await run_in_threadpool(service.chunk,session_id,seq,data,request.headers.get("x-content-sha256"))
            return {**result,"cloud_ack":bool(result.get("cloud_ack_segments")),"ack_scope":"local_spool"}
        except KeyError as exc:
            raise HTTPException(404,"Không tìm thấy phiên local.") from exc
        except MediaError as exc:
            raise HTTPException(409,str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        except OSError as exc:
            raise HTTPException(507,str(exc)) from exc

    @app.post("/api/live/sessions/{session_id}/frames")
    async def frame(session_id:str,request:Request):
        pipeline=app.state.live_pipelines.get(session_id)
        if not pipeline:
            raise HTTPException(404,"Không tìm thấy pipeline phiên.")
        if getattr(pipeline,"error",None):
            raise HTTPException(503,"Detector local failed; upload mode remains available.")
        try:
            if int(request.headers.get("content-length","0"))>pipeline.max_frame_bytes:
                raise HTTPException(413,"Sample frame exceeds limit.")
        except ValueError:
            raise HTTPException(400,"Invalid Content-Length.")
        if request.headers.get("content-type","").split(";",1)[0].lower()!="image/jpeg":
            raise HTTPException(415,"Frame cần là JPEG.")
        try:
            sequence=int(request.headers["x-sequence"])
            timestamp=int(request.headers["x-timestamp-ms"])
            return pipeline.submit(sequence,timestamp,await request.body())
        except KeyError as exc:
            raise HTTPException(400,"Thiếu X-Sequence hoặc X-Timestamp-Ms.") from exc
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc

    @app.get("/api/live/sessions/{session_id}/detections/latest")
    def latest_detections(session_id: str):
        pipeline=app.state.live_pipelines.get(session_id)
        if pipeline is None:
            raise HTTPException(404,"Không tìm thấy pipeline phiên.")
        if getattr(pipeline,"error",None):
            raise HTTPException(503,"Detector local failed; upload mode remains available.")
        return pipeline.detections() or {"sequence":-1,"timestamp_ms":0,"boxes":[]}

    @app.get("/api/live/sessions/{session_id}")
    def status(session_id:str):
        try:
            if session_id in service.sessions:
                result=service.status(session_id)
                pipeline=app.state.live_pipelines.get(session_id)
                if pipeline:
                    result.setdefault("local",{})["dropped_frames"]=pipeline.dropped
                    result["local"]["detector_error"]=getattr(pipeline,"error",None)
                    result["local"]["candidate_selected"]=pipeline.candidate_selected
                    result["local"]["candidate_deferred"]=pipeline.candidate_deferred
                    result["local"]["candidate_skipped"]=pipeline.candidate_skipped
                result["shutdown_requested"] = app.state.demo_shutdown_requested
                return result
            return remote.request("GET",f"/api/live/sessions/{session_id}")
        except RemoteError as exc:
            raise HTTPException(exc.status_code,str(exc)) from exc

    @app.post("/api/live/sessions/{session_id}/stop")
    def stop(session_id:str):
        pipeline=app.state.live_pipelines.get(session_id)
        if pipeline:
            pipeline.stop(timeout=10)
        if session_id not in service.sessions:
            try:
                return remote.request("POST",f"/api/live/sessions/{session_id}/stop",{})
            except RemoteError as exc:
                raise HTTPException(exc.status_code,str(exc)) from exc
        try:
            return service.stop(session_id)
        except KeyError as exc:
            raise HTTPException(404,"Không tìm thấy phiên local.") from exc
        except RemoteError as exc:
            raise HTTPException(503,"Dữ liệu local còn được giữ; backend xác nhận stop chưa sẵn sàng.") from exc

    @app.delete("/api/live/sessions/{session_id}",status_code=204)
    def delete_session(session_id:str):
        pipeline=app.state.live_pipelines.get(session_id)
        if pipeline:
            pipeline.stop()
        state=service.sessions.get(session_id)
        if state and state["status"] in ("recording","interrupted","spool_full","cloud_quota","finalizing"):
            try:
                service.stop(session_id)
            except (RemoteError,KeyError):
                raise HTTPException(503,"Chưa xác nhận được cloud stop; local spool được giữ lại.")
        try:
            remote.request("DELETE",f"/api/live/sessions/{session_id}")
        except RemoteError as exc:
            raise HTTPException(exc.status_code,str(exc)) from exc
        service.forget(session_id)
        app.state.live_pipelines.pop(session_id,None)

    @app.get("/api/live/sessions/{session_id}/video")
    async def stream_video(session_id: str, request: Request):
        path = f"/api/live/sessions/{session_id}/video"
        if request.url.query:
            path += "?" + request.url.query
        headers = {name: request.headers[name] for name in ("range", "if-range") if name in request.headers}
        try:
            upstream = await run_in_threadpool(remote.open_video, path, headers)
        except RemoteError as exc:
            raise HTTPException(exc.status_code, str(exc), headers=getattr(exc, "headers", None)) from exc

        def body():
            try:
                while block := upstream.read(256 * 1024):
                    yield block
            finally:
                upstream.close()

        forwarded = {key: upstream.headers[key] for key in
                     ("Content-Range", "Accept-Ranges", "Content-Length", "Last-Modified", "ETag",
                      "Cache-Control", "X-Video-Through-Ms", "X-Video-Version") if key in upstream.headers}
        return StreamingResponse(body(), media_type="video/mp4", status_code=upstream.status,
                                 headers=forwarded, background=BackgroundTask(upstream.close))

    @app.api_route("/api/live/sessions/{session_id}/{rest:path}",methods=["GET","POST","DELETE"])
    async def proxy(session_id:str,rest:str,request:Request):
        path=f"/api/live/sessions/{session_id}/{rest}"
        try:
            data=await request.body() if request.method in ("POST","DELETE") else None
            timeout=(float(os.environ.get("LIVE_MODEL_TIMEOUT_SECONDS","30"))+10
                     if rest.rstrip("/").endswith("search") else remote.timeout)
            if rest.startswith("video/"):
                timeout = float(os.environ.get("LIVE_VIDEO_TIMEOUT_SECONDS", "120"))
            headers={name:request.headers[name] for name in ("range","if-range") if name in request.headers}
            result=await run_in_threadpool(
                remote.request,request.method,path+(("?"+request.url.query) if request.url.query else ""),data,
                request.headers.get("content-type","application/json"),headers,timeout=timeout)
            if isinstance(result,RemotePayload):
                return Response(bytes(result),media_type=result.content_type,status_code=result.status_code,
                                headers=result.headers)
            return result
        except RemoteError as exc:
            raise HTTPException(exc.status_code,str(exc)) from exc

    return service
