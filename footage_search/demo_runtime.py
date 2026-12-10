"""Opt-in local coordination for the Mac demo launcher.

The launcher requests a drain; the browser still owns MediaRecorder and flushes
its last blob through the normal live stop path before processes are stopped.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import hmac
import os
import re
from threading import Lock

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


_admitted_app = ContextVar("demo_admitted_app", default=None)
_DRAIN_MESSAGE = "Demo đang tắt; chưa thể bắt đầu nạp hoặc thu video mới."


class DemoIngress:
    """Lease ingest requests before FastAPI reads a multipart/streaming body."""
    def __init__(self, app, owner):
        self.app, self.owner = app, owner

    async def __call__(self, scope, receive, send):
        path, method = scope.get("path", ""), scope.get("method", "")
        new_work = method == "POST" and (path in ("/api/clips", "/api/live/sessions") or
            re.fullmatch(r"/api/clips/[^/]+/retry", path) is not None)
        final_media = method in ("POST", "PUT") and re.fullmatch(
            r"/api/live/sessions/[^/]+/(?:chunks/[^/]+|frames|stop)", path) is not None
        if scope["type"] != "http" or not (new_work or final_media):
            return await self.app(scope, receive, send)
        with self.owner.state.demo_runtime_lock:
            rejected = new_work and self.owner.state.demo_shutdown_requested
            if not rejected:
                self.owner.state.demo_active_operations += 1
        if rejected:
            return await JSONResponse({"detail": _DRAIN_MESSAGE}, status_code=409)(scope, receive, send)
        admitted = _admitted_app.set(self.owner)
        try:
            return await self.app(scope, receive, send)
        finally:
            _admitted_app.reset(admitted)
            with self.owner.state.demo_runtime_lock:
                self.owner.state.demo_active_operations -= 1


@contextmanager
def demo_activity(app):
    """Prevent new ingest work during drain, including requests still writing files."""
    if _admitted_app.get() is app:
        yield
        return
    with app.state.demo_runtime_lock:
        if app.state.demo_shutdown_requested:
            raise HTTPException(409, _DRAIN_MESSAGE)
        app.state.demo_active_operations += 1
    try:
        yield
    finally:
        with app.state.demo_runtime_lock:
            app.state.demo_active_operations -= 1


def register_demo_runtime(app):
    app.state.demo_runtime_lock = Lock()
    app.state.demo_shutdown_requested = False
    app.state.demo_active_operations = 0
    token = os.environ.get("FOOTAGE_DEMO_TOKEN")
    runtime_id = os.environ.get("FOOTAGE_DEMO_ID")
    if not token or not runtime_id or os.environ.get("LIVE_ROLE", "local").lower() == "cloud":
        return
    app.add_middleware(DemoIngress, owner=app)

    def authorize(request):
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "Không có quyền điều khiển phiên demo này.")

    def status():
        with app.state.demo_runtime_lock:
            requested = app.state.demo_shutdown_requested
            operations = app.state.demo_active_operations
        active = []
        pending_spool = {}
        capture = getattr(app.state, "live_capture", None)
        if capture is not None:
            with capture.lock:
                for session_id, state in list(capture.sessions.items()):
                    # Prior-process spool metadata is deliberately excluded:
                    # it is preserved, not an active browser in this run.
                    if state["status"] not in ("stopped", "stopped_partial"):
                        active.append(session_id)
                    elif state.get("spool_bytes", 0):
                        active.append(session_id)
                        pending_spool[session_id] = state["spool_bytes"]
        pending = [{"clip_id": row["clip_id"], "status": row["status"]}
                   for row in app.state.store.clips() if row["status"] in ("queued", "running")]
        return {"runtime_id": runtime_id, "shutdown_requested": requested,
                "active_live_sessions": active, "pending_uploads": pending,
                "active_operations": operations, "pending_live_spool_bytes": pending_spool,
                "ready_to_stop": not active and not pending and not operations}

    @app.get("/api/demo/status")
    def demo_status(request: Request):
        authorize(request)
        return status()

    @app.post("/api/demo/prepare-stop")
    def prepare_stop(request: Request):
        authorize(request)
        with app.state.demo_runtime_lock:
            app.state.demo_shutdown_requested = True
        return status()
