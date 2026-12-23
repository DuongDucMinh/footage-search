"""Bounded, per-track round-robin caption admission for live candidates."""
from __future__ import annotations

from collections import deque
from base64 import b64decode
import json
import threading
from time import monotonic, sleep

from footage_search.captions import TEXT_STYLES, decode_caption, format_facts
from .store import LiveCapacityError, LiveConflict, LiveNotFound


class FairModelGate:
    """A FIFO single-flight gate shared by live caption and search calls."""
    def __init__(self):
        self.condition=threading.Condition()
        self.next_ticket=0
        self.serving=0

    def __enter__(self):
        with self.condition:
            ticket=self.next_ticket
            self.next_ticket+=1
            while ticket!=self.serving:
                self.condition.wait()
        return self

    def __exit__(self,*exc):
        with self.condition:
            self.serving+=1
            self.condition.notify_all()


class GatedSearchModel:
    """Share the FIFO with caption jobs per inference, never per search."""

    def __init__(self, model, gate):
        self._model, self._gate = model, gate

    def __getattr__(self, name):
        value = getattr(self._model, name)
        if name not in {"parse", "evaluate", "review_garment"} or not callable(value):
            return value

        def call(*args, **kwargs):
            with self._gate:
                return value(*args, **kwargs)
        return call


class CaptionScheduler:
    def __init__(self, store, model, *, max_jobs=128, max_bytes=32_000_000,
                 ttl_seconds=30, style="free_target", clock=monotonic,
                 media_wait_seconds=15, sleep_fn=sleep, model_gate=None,
                 refresh_interval_ms=6000):
        self.store, self.model = store, model
        self.max_jobs, self.max_bytes = max_jobs, max_bytes
        self.ttl_seconds, self.style, self.clock = ttl_seconds, style, clock
        self.media_wait_seconds, self.sleep_fn, self.model_gate = media_wait_seconds, sleep_fn, model_gate
        self.refresh_interval_ms=refresh_interval_ms
        self.lock = threading.Condition()
        self.jobs = {}
        self.order = deque()
        self.bytes = 0
        self.inflight_bytes = 0
        self.running = 0
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, name="live-caption-scheduler", daemon=True)
        self.thread.start()
        for stored in self.store.pending_candidates():
            body=stored["body"]
            session=self.store.get(stored["session_id"])
            if not session or session["status"] not in ("recording","finalizing"):
                self.store.fail_candidate(stored["session_id"],body["evidence_id"],"recovered_after_stop")
                continue
            key=(stored["session_id"],str(body["track_id"]))
            size=len(stored["crop"])+len(stored["scene"])
            with self.lock:
                if len(self.jobs)+self.running>=self.max_jobs or self.bytes+self.inflight_bytes+size>self.max_bytes:
                    seq=self.store.fail_candidate(stored["session_id"],body["evidence_id"],"recovery_queue_full")
                    if seq is not None: self._finish_window(stored["session_id"],seq)
                    continue
                self.jobs[key]={**body,"crop":stored["crop"],"scene":stored["scene"],"received":self.clock()}
                self.order.append(key); self.bytes+=size
                self.lock.notify()

    def submit(self, session_id, body):
        crop = b64decode(body["crop_jpeg_b64"], validate=True)
        scene = b64decode(body["scene_jpeg_b64"], validate=True)
        key = (session_id, str(body["track_id"]))
        size = len(crop) + len(scene)
        if size > self.max_bytes:
            raise ValueError("candidate images exceed admission byte limit")
        try:
            self.store.ensure_capacity(size)
        except LiveCapacityError:
            self.store.skip_candidate(session_id,int(body["window_seq"]),"cloud_disk_reserve")
            return {"accepted":False,"reason":"cloud_disk_reserve"}
        job = {**body, "crop": crop, "scene": scene, "received": self.clock(),
               "window_seq": int(body["window_seq"])}
        with self.lock:
            old = self.jobs.get(key)
            if old:
                if self.bytes+self.inflight_bytes - len(old["crop"]) - len(old["scene"]) + size > self.max_bytes:
                    self.store.skip_candidate(session_id,int(body["window_seq"]),"candidate_byte_limit")
                    return {"accepted":False,"reason":"candidate_byte_limit"}
                self.bytes -= len(old["crop"]) + len(old["scene"])
                self.bytes += size
                old_window=self.store.fail_candidate(session_id,old["evidence_id"],"replaced_by_newer_track_frame")
                if old_window is not None:
                    self._finish_window(session_id,old_window)
                try:
                    accepted=self.store.accept_candidate(session_id,body,crop,scene)
                except LiveCapacityError:
                    self.bytes-=size
                    self.jobs.pop(key,None)
                    self.store.skip_candidate(session_id,int(body["window_seq"]),"cloud_disk_reserve")
                    return {"accepted":False,"reason":"cloud_disk_reserve"}
                if accepted.get("duplicate"):
                    self.bytes-=size
                    del self.jobs[key]
                    return {"accepted":True,"candidate_id":body.get("evidence_id"),"duplicate":True}
                self.jobs[key] = job
            else:
                if len(self.jobs)+self.running >= self.max_jobs or self.bytes+self.inflight_bytes + size > self.max_bytes:
                    self.store.skip_candidate(session_id, int(body["window_seq"]), "caption_queue_full")
                    return {"accepted":False,"reason":"caption_queue_full"}
                try:
                    accepted=self.store.accept_candidate(session_id,body,crop,scene)
                except LiveCapacityError:
                    self.store.skip_candidate(session_id,int(body["window_seq"]),"cloud_disk_reserve")
                    return {"accepted":False,"reason":"cloud_disk_reserve"}
                if accepted.get("duplicate"):
                    return {"accepted":True,"candidate_id":body.get("evidence_id"),"duplicate":True}
                self.jobs[key] = job
                self.order.append(key)
                self.bytes += size
            self.lock.notify()
        return {"accepted":True,"candidate_id":body.get("evidence_id"),"replaced":bool(old)}

    def _run(self):
        while not self.stop_event.is_set():
            with self.lock:
                while not self.order and not self.stop_event.is_set():
                    self.lock.wait(timeout=.5)
                if self.stop_event.is_set():
                    return
                key = self.order.popleft()
                job = self.jobs.pop(key, None)
                if not job:
                    continue
                job_bytes=len(job["crop"])+len(job["scene"])
                self.bytes -= job_bytes
                self.inflight_bytes+=job_bytes
                self.running+=1
            session_id = key[0]
            try:
                session_state=self.store.get(session_id)
                if (not session_state or session_state["status"] not in ("recording","finalizing") or
                        not self.store.candidate_exists(session_id,job["evidence_id"])):
                    continue
                age = self.clock() - job["received"]
                if age > self.ttl_seconds:
                    self.store.fail_candidate(session_id, job["evidence_id"], "candidate_ttl")
                    self._finish_window(session_id, job["window_seq"])
                    continue
                media_deadline = self.clock() + min(self.media_wait_seconds, self.ttl_seconds)
                segment = None
                while segment is None and self.clock() < media_deadline and not self.stop_event.is_set():
                    segment = self.store.segment_for(session_id, int(job["offset_ms"]))
                    if segment is None:
                        self.sleep_fn(min(.1,max(0,media_deadline-self.clock())))
                if self.stop_event.is_set():
                    # Leave the durable candidate row and pending counter for recovery.
                    continue
                session_state=self.store.get(session_id)
                if (not session_state or session_state["status"] not in ("recording","finalizing") or
                        not self.store.candidate_exists(session_id,job["evidence_id"])):
                    continue
                if segment is None:
                    self.store.fail_candidate(session_id, job["evidence_id"], "media_not_committed")
                    self._finish_window(session_id, job["window_seq"])
                    continue
                previous=self.store.latest_observation_offset(session_id,job["track_id"])
                if previous is not None and int(job["offset_ms"])-int(previous)<self.refresh_interval_ms:
                    self.store.fail_candidate(session_id,job["evidence_id"],"track_refresh_cooldown")
                    self._finish_window(session_id,job["window_seq"])
                    continue
                scope_verified = (job.get("detection_scope_version") == 1
                                  and job.get("overlap_detected") is False)
                if self.model_gate:
                    with self.model_gate:
                        if not self.store.candidate_exists(session_id, job["evidence_id"]):
                            continue
                        raw = self.model.caption_variant(__import__("base64").b64encode(job["crop"]).decode(), self.style)
                else:
                    raw = self.model.caption_variant(__import__("base64").b64encode(job["crop"]).decode(), self.style)
                facts, parsed = decode_caption(raw, self.style)
                caption = raw if self.style in TEXT_STYLES else format_facts(facts)
                item = {"evidence_id":job.get("evidence_id"),"track_id":job["track_id"],
                        "offset_ms":int(job["offset_ms"]),"window_seq":job["window_seq"],
                        "segment_seq":segment["seq"],"bbox":job.get("bbox"),
                        "overlap_detected":not scope_verified,
                        "crop_jpeg":job["crop"],"scene_jpeg":job["scene"],
                        "caption":caption,"caption_raw":raw,"caption_style":self.style,"facts":facts}
                # Stop can close a window while the model is still generating.
                if not self.store.candidate_exists(session_id, job["evidence_id"]):
                    continue
                self.store.publish_observation(session_id, item)
                self._finish_window(session_id, job["window_seq"])
            except Exception as exc:
                if not self.stop_event.is_set():
                    self.store.fail_candidate(session_id, job["evidence_id"], "caption_error")
                    self.store.set_error(session_id, str(exc))
                    self._finish_window(session_id, job["window_seq"])
            finally:
                with self.lock:
                    self.inflight_bytes=max(0,self.inflight_bytes-job_bytes)
                    self.running=max(0,self.running-1)

    def _finish_window(self, session_id, window_seq):
        try:
            self.store.finalize_closing(session_id, window_seq)
        except (LiveNotFound, LiveConflict):
            pass

    def close(self, timeout=20):
        self.stop_event.set()
        with self.lock:
            self.lock.notify_all()
        self.thread.join(timeout=timeout)
