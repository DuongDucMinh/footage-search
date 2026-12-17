"""Latest-frame local detector/tracker with a separate cloud candidate sender."""
from __future__ import annotations

from base64 import b64encode
from collections import deque
import json
import os
from pathlib import Path
import queue
import threading
from time import monotonic, sleep
from uuid import uuid4

from .local import LiveRemote, RemoteError
from footage_search.visuals import has_other_person_overlap
from .tracks import LiveTrackIds


WINDOW_MS = 5000


class FramePipeline:
    def __init__(self, session_id, remote: LiveRemote, *, detector=None, clock=monotonic,
                 queue_bytes=16_000_000, max_frame_bytes=2_000_000,
                 retry_attempts=3, retry_backoff_seconds=.2, sender_queue_events=32768,
                 candidate_rate=None, candidate_burst=1, refresh_interval_ms=6000):
        self.session_id, self.remote = session_id, remote
        # One stable identity namespace per tracker lifetime. A temporary
        # detector cadence gap does not imply that ByteTrack's ID changed.
        self.track_ids = LiveTrackIds(session_id)
        self.track_batch_ms = 1000
        self.track_batch_seq = 0
        self.pending_track_batch = None
        self.track_batches_sent = 0
        self.track_batches_failed = 0
        self.tracking_error = None
        self.tracking_through_ms = 0
        self.tracking_blocked = False
        self.detector, self.clock = detector, clock
        self.max_frame_bytes = max_frame_bytes
        self.frame_lock = threading.Condition()
        self.latest = None
        self.latest_detection = None
        self.last_seq, self.last_ms = -1, -1
        self.dropped = 0
        self.closed = False
        self.sender_capacity=max(3,sender_queue_events)
        self.sender_control_reserve=min(2048,max(2,self.sender_capacity//16))
        self.sender_candidate_limit=self.sender_capacity-self.sender_control_reserve
        self.sender_queue = queue.Queue(maxsize=self.sender_capacity)
        self.sender_bytes = 0
        self.sender_byte_limit = queue_bytes
        self.retry_attempts=retry_attempts
        self.retry_backoff_seconds=retry_backoff_seconds
        self.candidate_rate=float(candidate_rate if candidate_rate is not None else os.environ.get("LIVE_CANDIDATE_RATE","2"))
        self.candidate_burst=max(1,min(2,int(candidate_burst)))
        self.refresh_interval_ms=int(refresh_interval_ms)
        self.candidate_selected=0
        self.candidate_deferred=0
        self.candidate_skipped=0
        self.last_admitted={}
        self.inflight_tracks=set()
        self.sender_lock = threading.Lock()
        self.worker = threading.Thread(target=self._detect_loop, name=f"live-detect-{session_id[:6]}", daemon=True)
        self.sender = threading.Thread(target=self._send_loop, name=f"live-send-{session_id[:6]}", daemon=True)
        self.worker.start(); self.sender.start()

    def submit(self, sequence: int, timestamp_ms: int, jpeg: bytes):
        if not jpeg or len(jpeg) > self.max_frame_bytes:
            raise ValueError("sample frame is empty or too large")
        if sequence < 0 or timestamp_ms < 0:
            raise ValueError("frame sequence/time must be non-negative")
        with self.frame_lock:
            if sequence <= self.last_seq or timestamp_ms < self.last_ms:
                raise ValueError("frame sequence/time must be monotonic")
            if self.latest is not None:
                self.dropped += 1
            self.latest = (sequence,timestamp_ms,jpeg)
            self.last_seq,self.last_ms=sequence,timestamp_ms
            self.frame_lock.notify()
        return {"accepted":True,"sequence":sequence}

    def detections(self):
        with self.frame_lock:
            return dict(self.latest_detection) if self.latest_detection is not None else None

    def _publish_detections(self, sequence, timestamp, boxes):
        with self.frame_lock:
            self.latest_detection = {"sequence":sequence,"timestamp_ms":timestamp,"boxes":boxes}

    def _load_detector(self):
        if self.detector is not None:
            return self.detector
        from ultralytics import YOLO
        weights=os.environ.get("FOOTAGE_DETECTOR","models/yolo11n.pt")
        if not Path(weights).is_file():
            raise RuntimeError(f"detector weights unavailable: {weights}")
        self.detector=YOLO(weights)
        return self.detector

    def _event(self, value):
        size=sum(len(v) if isinstance(v,bytes) else len(v.encode())
                 for key,v in value.items() if isinstance(v,bytes) or key.endswith("_b64"))
        if value.get("kind") == "track_batch":
            size += len(json.dumps(value.get("samples",[]),separators=(",",":")).encode())
        blocking_control=False
        with self.sender_lock:
            control=value.get("kind") in ("open","close","skip","stop","track_batch")
            if (self.sender_queue.qsize()>=self.sender_candidate_limit or self.sender_bytes+size > self.sender_byte_limit) and not control:
                self.dropped += 1
                return False
            if control:
                # Reserve bytes under the lock, then wait outside it. Holding the
                # lock during a blocking put can prevent the sender from releasing
                # bytes after dequeue when a full queue is under pressure.
                self.sender_bytes += size
                blocking_control=True
            else:
                try:
                    self.sender_queue.put_nowait((value,size))
                except queue.Full:
                    self.dropped += 1
                    return False
                self.sender_bytes += size
                return True
        if blocking_control:
            try:
                self.sender_queue.put((value,size))
            except BaseException:
                with self.sender_lock:
                    self.sender_bytes=max(0,self.sender_bytes-size)
                raise
        return True

    def _record_track_frame(self, timestamp_ms, samples):
        bucket_start = (timestamp_ms // self.track_batch_ms) * self.track_batch_ms
        if self.pending_track_batch is not None and self.pending_track_batch["start_ms"] != bucket_start:
            self._flush_track_batch()
        if self.pending_track_batch is None:
            self.pending_track_batch = {"kind":"track_batch",
                "generation_id":self.track_ids.generation_id,"batch_seq":self.track_batch_seq,
                "start_ms":bucket_start,"through_ms":timestamp_ms,"samples":[]}
        batch = self.pending_track_batch
        batch["through_ms"] = timestamp_ms
        batch["samples"].extend(samples)

    def _flush_track_batch(self, *, final=False, kind="capture"):
        batch = self.pending_track_batch
        if batch is None:
            return
        batch["samples"].sort(key=lambda item:(item[0],item[1]))
        batch["tracking_kind"] = kind
        batch["final"] = bool(final)
        self._event(batch)
        self.track_batch_seq += 1
        self.pending_track_batch = None

    def _detect_loop(self):
        try:
            import cv2
            import numpy as np
            detector=self._load_detector()
            from footage_search.worker import detector_device
            device=detector_device()
            active={}
            tokens=float(self.candidate_burst)
            budget_mark_ms=0
            previous_window=-1
            while True:
                with self.frame_lock:
                    while self.latest is None and not self.closed:
                        self.frame_lock.wait(.5)
                    if self.latest is None and self.closed:
                        break
                    sequence,timestamp,jpeg=self.latest
                    self.latest=None
                window=timestamp//WINDOW_MS
                if window>previous_window:
                    for empty in range(previous_window+1,window):
                        self._event({"kind":"open","window_seq":empty,"start_ms":empty*WINDOW_MS,"end_ms":(empty+1)*WINDOW_MS})
                    if previous_window>=0:
                        for closed in range(previous_window,window):
                            end=(closed+1)*WINDOW_MS
                            self._event({"kind":"close","window_seq":closed,"partial":False,"end_ms":end})
                    else:
                        for empty in range(0,window):
                            self._event({"kind":"close","window_seq":empty,"partial":False,"end_ms":(empty+1)*WINDOW_MS})
                    self._event({"kind":"open","window_seq":window,"start_ms":window*WINDOW_MS,"end_ms":(window+1)*WINDOW_MS})
                    previous_window=window
                frame=cv2.imdecode(np.frombuffer(jpeg,dtype=np.uint8),cv2.IMREAD_COLOR)
                if frame is None:
                    self.dropped+=1
                    self._publish_detections(sequence,timestamp,[])
                    self._event({"kind":"skip","window_seq":window,"reason":"invalid_frame"})
                    continue
                try:
                    result=detector.track(frame,persist=True,tracker="bytetrack.yaml",classes=[0],
                                          device=device,verbose=False)[0]
                    boxes=result.boxes
                    if boxes.id is None:
                        self._publish_detections(sequence,timestamp,[])
                        self._record_track_frame(timestamp,[])
                        continue
                    ids=boxes.id.int().cpu().tolist()
                    coords=boxes.xyxy.int().cpu().tolist()
                    height,width=frame.shape[:2]
                    clean_boxes=[(max(0,left),max(0,top),min(width,right),min(height,bottom))
                                 for left,top,right,bottom in coords]
                    detections=[]
                    track_samples=[]
                    preview_boxes=[]
                    for detection_index,(raw_id,(left,top,right,bottom)) in enumerate(zip(ids,clean_boxes)):
                        left,top=max(0,left),max(0,top); right,bottom=min(width,right),min(height,bottom)
                        if right<=left or bottom<=top:
                            self._event({"kind":"skip","window_seq":window,"reason":"invalid_bbox"}); continue
                        track_key=int(raw_id)
                        first_seen=active.setdefault(track_key,timestamp)
                        track_id=self.track_ids.for_tracker_id(track_key)
                        preview_boxes.append({"track_id":track_id,"bbox":[round(left/width,6),round(top/height,6),round(right/width,6),round(bottom/height,6)]})
                        track_samples.append([timestamp,track_key,
                            max(0,min(65535,round(left*65535/width))),
                            max(0,min(65535,round(top*65535/height))),
                            max(0,min(65535,round(right*65535/width))),
                            max(0,min(65535,round(bottom*65535/height)))])
                        crop=frame[top:bottom,left:right]
                        if min(crop.shape[:2])<48:
                            self.candidate_skipped+=1; continue
                        if max(crop.shape[:2])>560:
                            scale=560/max(crop.shape[:2]); crop=cv2.resize(crop,(max(1,round(crop.shape[1]*scale)),max(1,round(crop.shape[0]*scale))))
                        last=self.last_admitted.get(track_id)
                        if track_id not in self.inflight_tracks and (last is None or timestamp-last>=self.refresh_interval_ms):
                            other_boxes=[box for index,box in enumerate(clean_boxes) if index != detection_index]
                            overlap_detected=has_other_person_overlap((left,top,right,bottom),other_boxes)
                            detections.append((track_id,first_seen,left,top,right,bottom,crop,overlap_detected))
                    self._record_track_frame(timestamp,track_samples)
                    self._publish_detections(sequence,timestamp,preview_boxes)
                    elapsed=max(0,timestamp-budget_mark_ms)
                    tokens=min(float(self.candidate_burst),tokens+elapsed*self.candidate_rate/1000.0)
                    budget_mark_ms=timestamp
                    # Select the oldest unseen track first; after first coverage, refresh the
                    # track with the stalest admitted caption. Only selected crops are encoded.
                    detections.sort(key=lambda item:(self.last_admitted.get(item[0],-1),item[1],-
                                      ((item[4]-item[2])*(item[5]-item[3]))))
                    selected=[]
                    while tokens>=1 and detections:
                        candidate=detections.pop(0)
                        if candidate[0] in self.inflight_tracks:
                            continue
                        selected.append(candidate)
                        tokens-=1
                    self.candidate_deferred+=len(detections)
                    scene_jpeg=None
                    if selected:
                        scene_ok,scene=cv2.imencode(".jpg",frame,[int(cv2.IMWRITE_JPEG_QUALITY),78])
                        if scene_ok:
                            scene_jpeg=b64encode(scene.tobytes()).decode()
                    for track_id,first_seen,left,top,right,bottom,crop,overlap_detected in selected:
                        crop_ok,crop_jpg=cv2.imencode(".jpg",crop,[int(cv2.IMWRITE_JPEG_QUALITY),85])
                        if not crop_ok or scene_jpeg is None:
                            self.candidate_skipped+=1
                            continue
                        event={"kind":"candidate","evidence_id":uuid4().hex,"track_id":track_id,
                               "sequence":sequence,"offset_ms":timestamp,"window_seq":window,
                               "window_start_ms":window*WINDOW_MS,"window_end_ms":(window+1)*WINDOW_MS,
                               "bbox":[round(left/width,6),round(top/height,6),round(right/width,6),round(bottom/height,6)],
                               "overlap_detected":overlap_detected,
                               "detection_scope_version":1,
                               "crop_jpeg_b64":b64encode(crop_jpg.tobytes()).decode(),
                               "scene_jpeg_b64":scene_jpeg}
                        with self.frame_lock:
                            self.inflight_tracks.add(track_id)
                            self.last_admitted[track_id]=timestamp
                        if self._event(event):
                            self.candidate_selected+=1
                        else:
                            with self.frame_lock:
                                self.inflight_tracks.discard(track_id)
                                self.last_admitted.pop(track_id,None)
                except Exception as exc:
                    self._publish_detections(sequence,timestamp,[])
                    self._event({"kind":"skip","window_seq":window,"reason":"detector_error"})
            if previous_window>=0:
                self._event({"kind":"close","window_seq":previous_window,"partial":True,"end_ms":max(0,self.last_ms+1),"reason":"session_stopped"})
            self._flush_track_batch(final=True)
        except Exception as exc:
            self.error=str(exc)
        finally:
            self.sender_queue.put(({"kind":"stop"},0))

    def _send_loop(self):
        while True:
            event,size=self.sender_queue.get()
            with self.sender_lock:
                self.sender_bytes=max(0,self.sender_bytes-size)
            if event["kind"]=="stop":
                return
            kind=event.pop("kind")
            delivered=False
            for attempt in range(self.retry_attempts):
                try:
                    if kind=="open":
                        self.remote.request("PUT",f"/internal/live/sessions/{self.session_id}/windows/{event['window_seq']}?start_ms={event['start_ms']}&end_ms={event['end_ms']}",{})
                    elif kind=="close":
                        self.remote.request("POST",f"/internal/live/sessions/{self.session_id}/windows/{event['window_seq']}/close",event)
                    elif kind=="candidate":
                        result=self.remote.request("POST",f"/internal/live/sessions/{self.session_id}/observations",event)
                        if not result.get("accepted",True):
                            self.candidate_skipped+=1
                    elif kind=="track_batch":
                        if self.tracking_blocked:
                            self.track_batches_failed+=1
                            delivered=True
                            break
                        event["kind"]=event.pop("tracking_kind","capture")
                        result=self.remote.request("POST",f"/internal/live/sessions/{self.session_id}/track-batches",event)
                        self.track_batches_sent+=1
                        self.tracking_through_ms=max(self.tracking_through_ms,int(result.get("track_through_ms",0)))
                    elif kind=="skip":
                        self.remote.request("POST",f"/internal/live/sessions/{self.session_id}/windows/{event['window_seq']}/skip",{"reason":event["reason"]})
                    delivered=True
                    break
                except RemoteError:
                    if attempt+1<self.retry_attempts:
                        sleep(self.retry_backoff_seconds*(2**attempt))
            if not delivered:
                self.dropped+=1
                if kind=="track_batch":
                    self.track_batches_failed+=1
                    self.tracking_error="tracking batch could not be acknowledged"
                    self.tracking_blocked=True
            if kind=="candidate":
                with self.frame_lock:
                    self.inflight_tracks.discard(event["track_id"])

    def stop(self, timeout=5):
        with self.frame_lock:
            self.closed=True
            self.frame_lock.notify_all()
        self.worker.join(timeout)
        self.sender.join(timeout)
        return {"dropped_frames":self.dropped,"detector_error":getattr(self,"error",None),
                "sender_pending":self.sender_queue.qsize(),"candidate_selected":self.candidate_selected,
                "candidate_deferred":self.candidate_deferred,"candidate_skipped":self.candidate_skipped,
                "track_batches_sent":self.track_batches_sent,"track_batches_failed":self.track_batches_failed,
                "tracking_error":self.tracking_error,"tracking_through_ms":self.tracking_through_ms}
