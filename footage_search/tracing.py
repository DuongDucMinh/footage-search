"""Local trace events and aggregate Ollama usage."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from threading import Lock
from time import monotonic
from uuid import uuid4

try:
    from opentelemetry import trace as otel
except ImportError:
    otel = None


_active = ContextVar("footage_trace", default=None)
_write_lock = Lock()
logger = logging.getLogger(__name__)


class Trace:
    def __init__(self, operation, **settings):
        self.started = monotonic()
        self.data = {
            "trace_id": uuid4().hex,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "operation": operation,
            "settings": settings,
            "stages_ms": {},
            "counts": {},
            "model": {
                "calls": 0, "errors": 0, "prompt_tokens": 0, "output_tokens": 0,
                "total_duration_ms": 0, "load_duration_ms": 0, "request_ms": 0,
            },
        }

    @contextmanager
    def activate(self):
        token = _active.set(self)
        try:
            if otel is None:
                yield self
            else:
                tracer = otel.get_tracer(__name__)
                with tracer.start_as_current_span(self.data["operation"]) as span:
                    span.set_attribute("footage.trace_id", self.data["trace_id"])
                    yield self
        finally:
            _active.reset(token)

    @contextmanager
    def measure(self, name):
        started = monotonic()
        try:
            if otel is None:
                yield
            else:
                with otel.get_tracer(__name__).start_as_current_span(name):
                    yield
        finally:
            steps = self.data["stages_ms"]
            steps[name] = round(steps.get(name, 0) + (monotonic() - started) * 1000, 3)

    def write(self, root, error=None):
        self.data["elapsed_ms"] = round((monotonic() - self.started) * 1000, 3)
        self.data["status"] = "error" if error else "ok"
        if error:
            self.data["error_type"] = type(error).__name__
        if root is not None:
            try:
                with _write_lock, (root / "traces.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(self.data, ensure_ascii=False) + "\n")
            except OSError:
                logger.warning("Không thể lưu trace %s.", self.data["trace_id"], exc_info=True)
        return self.data


def record_model(model_name, reply, elapsed_seconds, *, failed=False):
    active = _active.get()
    if active is None:
        return
    stats = active.data["model"]
    stats.setdefault("models", {})
    stats["models"][model_name] = stats["models"].get(model_name, 0) + 1
    stats["calls"] += 1
    stats["request_ms"] += round(elapsed_seconds * 1000, 3)
    if failed or not isinstance(reply, dict):
        stats["errors"] += 1
    if not isinstance(reply, dict):
        return
    for source, target, divisor in (
        ("prompt_eval_count", "prompt_tokens", 1), ("eval_count", "output_tokens", 1),
        ("total_duration", "total_duration_ms", 1_000_000),
        ("load_duration", "load_duration_ms", 1_000_000),
    ):
        value = reply.get(source)
        if isinstance(value, (int, float)):
            stats[target] += value / divisor if divisor > 1 else value
