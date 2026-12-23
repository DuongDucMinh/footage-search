"""Synthetic local detector and cloud sender tests; no webcam or model weights."""
from __future__ import annotations

from threading import Event, Thread
import time
import builtins

import cv2
import numpy as np

from footage_search.live.local import LiveRemote, RemoteError
from footage_search.live.pipeline import FramePipeline


def test_injected_detector_can_select_cpu_without_torch_on_macos(monkeypatch):
    from footage_search import worker
    real_import = builtins.__import__

    def without_torch(name, *args, **kwargs):
        if name == "torch.backends":
            raise ModuleNotFoundError("No module named 'torch'")
        return real_import(name, *args, **kwargs)

    monkeypatch.delenv("FOOTAGE_DEVICE", raising=False)
    monkeypatch.setattr(worker.sys, "platform", "darwin")
    monkeypatch.setattr(builtins, "__import__", without_torch)
    assert worker.detector_device() == "cpu"


class FakeIds:
    def int(self):
        return self

    def cpu(self):
        return self

    def tolist(self):
        return [7]


class FakeCoords(FakeIds):
    def tolist(self):
        return [[10, 10, 110, 110]]


class FakeBoxes:
    id = FakeIds()
    xyxy = FakeCoords()

    def __init__(self):
        pass


class SyntheticDetector:
    def __init__(self, *, entered=None, release=None):
        self.entered, self.release = entered, release
        self.calls = 0

    def track(self, frame, **_kwargs):
        self.calls += 1
        if self.entered and self.calls == 1:
            self.entered.set()
            assert self.release.wait(3)
        return [type("Result", (), {"boxes": FakeBoxes()})()]


def synthetic_jpeg():
    ok, encoded = cv2.imencode(".jpg", np.full((128, 160, 3), 120, dtype=np.uint8))
    assert ok
    return encoded.tobytes()


class RetryRemote(LiveRemote):
    def __init__(self):
        super().__init__("http://fixture.invalid")
        self.candidate_ids = []
        self.candidate_attempts = 0
        self.events = []

    def request(self, method, path, data=None, content_type="application/json", headers=None):
        if "/observations" in path:
            self.candidate_attempts += 1
            self.candidate_ids.append(data["evidence_id"])
            if self.candidate_attempts == 1:
                raise RemoteError("synthetic dropped ACK")
        self.events.append((method, path, data))
        return {"accepted": True}


def test_candidate_retry_reuses_stable_evidence_id_after_lost_ack():
    remote = RetryRemote()
    detector = SyntheticDetector()
    pipeline = FramePipeline("session1", remote, detector=detector,
                             retry_attempts=3, retry_backoff_seconds=0.001)

    pipeline.submit(0, 1000, synthetic_jpeg())
    result = pipeline.stop(timeout=3)

    assert result["detector_error"] is None
    assert remote.candidate_attempts == 2
    assert len(set(remote.candidate_ids)) == 1
    assert remote.candidate_ids[0].isalnum()
    assert any("/windows/0/close" in path for _, path, _ in remote.events)


def test_latest_frame_slot_bounds_backlog_without_losing_newest_sample():
    remote = RetryRemote()
    entered, release = Event(), Event()
    detector = SyntheticDetector(entered=entered, release=release)
    pipeline = FramePipeline("session2", remote, detector=detector,
                             candidate_rate=10000, candidate_burst=2,
                             refresh_interval_ms=0)
    frame = synthetic_jpeg()

    pipeline.submit(0, 1000, frame)
    assert entered.wait(2)
    for sequence in range(1, 10):
        pipeline.submit(sequence, 1000 + sequence * 100, frame)
    release.set()
    result = pipeline.stop(timeout=3)

    assert result["detector_error"] is None
    assert result["dropped_frames"] == 8
    assert detector.calls == 2  # first frame plus the newest slot value
    candidates = [event[2] for event in remote.events if "/observations" in event[1]]
    assert candidates[0]["sequence"] == 0


def test_raw_track_id_keeps_identity_across_sampling_gaps_and_windows():
    remote = RetryRemote()
    detector = SyntheticDetector()
    pipeline = FramePipeline("session5", remote, detector=detector,
                             candidate_rate=10000, candidate_burst=2,
                             refresh_interval_ms=0)
    frame = synthetic_jpeg()
    timestamps = list(range(0, 5201, 200)) + [5801]

    try:
        for sequence, timestamp in enumerate(timestamps):
            pipeline.submit(sequence, timestamp, frame)
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and detector.calls < sequence + 1:
                time.sleep(0.005)
            assert detector.calls == sequence + 1
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                sent = sum("/observations" in path for _, path, _ in remote.events)
                if sent >= sequence + 1:
                    break
                time.sleep(0.005)
            assert sent >= sequence + 1
    finally:
        result = pipeline.stop(timeout=3)

    candidates = [data for _, path, data in remote.events if "/observations" in path]
    assert len(candidates) == len(timestamps)
    track_ids = [candidate["track_id"] for candidate in candidates]
    assert len(set(track_ids[:-1])) == 1
    # A 601 ms sampling gap does not prove a new person when the persistent
    # tracker still reports the same raw ID. Identity changes only with raw ID
    # or a new pipeline generation.
    assert track_ids[-1] == track_ids[-2]
    assert result["detector_error"] is None
    assert any("/windows/0/close" in path for _, path, _ in remote.events)
    assert any("/windows/1?start_ms=5000" in path for _, path, _ in remote.events)


def test_window_open_and_close_control_events_survive_candidate_byte_pressure():
    remote = RetryRemote()
    pipeline = FramePipeline("session3", remote, detector=SyntheticDetector(),
                             queue_bytes=1, sender_queue_events=8)

    pipeline.submit(0, 1000, synthetic_jpeg())
    result = pipeline.stop(timeout=3)

    paths = [path for _, path, _ in remote.events]
    assert any("/windows/0?start_ms=0" in path for path in paths)
    assert any("/windows/0/close" in path for path in paths)
    assert remote.candidate_attempts == 0
    assert result["dropped_frames"] >= 1


def test_window_close_control_is_retained_when_candidate_queue_is_full():
    entered, release = Event(), Event()

    class SlowControlRemote(RetryRemote):
        def request(self, method, path, data=None, content_type="application/json", headers=None):
            if "/windows/0?start_ms=" in path:
                entered.set()
                assert release.wait(2)
            return super().request(method, path, data, content_type, headers)

    remote = SlowControlRemote()
    pipeline = FramePipeline("session4", remote, detector=SyntheticDetector(),
                             queue_bytes=4096, sender_queue_events=1)
    try:
        assert pipeline._event({"kind": "open", "window_seq": 0, "start_ms": 0, "end_ms": 5000})
        assert entered.wait(2)
        assert pipeline._event({"kind": "candidate", "evidence_id": "e1",
                                "track_id": "track1",
                                "crop_jpeg_b64": "Y3JvcA==", "scene_jpeg_b64": "c2NlbmU="})
        close_queued = pipeline._event({"kind": "close", "window_seq": 0,
                                        "partial": False, "end_ms": 5000})
    finally:
        release.set()
        pipeline.stop(timeout=3)

    assert close_queued is True
    assert any("/windows/0/close" in path for _, path, _ in remote.events)


def test_detector_bbox_batch_is_sent_even_when_caption_crop_is_not_admitted():
    class TinyIds(FakeIds):
        def tolist(self):
            return [7]

    class TinyCoords(FakeCoords):
        def tolist(self):
            return [[10, 10, 40, 40]]

    class TinyBoxes:
        id = TinyIds()
        xyxy = TinyCoords()

    class TinyDetector:
        def track(self, _frame, **_kwargs):
            return [type("Result", (), {"boxes": TinyBoxes()})()]

    remote = RetryRemote()
    pipeline = FramePipeline("session-tracking", remote, detector=TinyDetector(),
                             candidate_rate=0, candidate_burst=1)
    pipeline.submit(0, 2500, synthetic_jpeg())
    result = pipeline.stop(timeout=3)

    batches = [data for _, path, data in remote.events if "/track-batches" in path]
    assert result["candidate_skipped"] == 1
    assert remote.candidate_attempts == 0
    assert len(batches) == 1
    batch = batches[0]
    assert batch["batch_seq"] == 0
    assert batch["start_ms"] == 2000 and batch["through_ms"] == 2500
    assert batch["samples"] == [[2500, 7, 4096, 5120, 16384, 20480]]
    assert batch["generation_id"] == pipeline.track_ids.generation_id
    assert batch["kind"] == "capture" and batch["final"] is True


def test_blocked_control_enqueue_does_not_hold_sender_lock():
    entered, release, enqueuing = Event(), Event(), Event()

    class SlowRemote(RetryRemote):
        def request(self, method, path, data=None, content_type="application/json", headers=None):
            if "/windows/0?start_ms=" in path:
                entered.set()
                assert release.wait(2)
            return super().request(method,path,data,content_type,headers)

    remote=SlowRemote()
    pipeline=FramePipeline("sender-lock",remote,detector=SyntheticDetector(),sender_queue_events=1)
    producer=None
    try:
        pipeline._event({"kind":"open","window_seq":0,"start_ms":0,"end_ms":5000})
        assert entered.wait(2)
        for _ in range(pipeline.sender_queue.maxsize):
            pipeline.sender_queue.put(({"kind":"skip","window_seq":0,"reason":"fixture"},0))
        producer=Thread(target=lambda: (enqueuing.set(), pipeline._event(
            {"kind":"close","window_seq":0,"partial":False,"end_ms":5000})))
        producer.start()
        assert enqueuing.wait(1)
        assert pipeline.sender_lock.acquire(timeout=.5)
        pipeline.sender_lock.release()
    finally:
        release.set()
        if producer:
            producer.join(2)
        pipeline.stop(timeout=3)
    assert producer is not None and not producer.is_alive()


def test_clean_tall_narrow_person_gets_first_caption_without_losing_other_boxes():
    class Ids(FakeIds):
        def tolist(self):
            return [1, 2, 3]

    class Coords(FakeCoords):
        def tolist(self):
            return [[0, 0, 85, 120], [25, 20, 105, 120], [115, 5, 149, 115]]

    class Boxes:
        id, xyxy = Ids(), Coords()

    class Detector:
        def track(self, frame, **kwargs):
            return [type("Result", (), {"boxes": Boxes()})()]

    remote = RetryRemote()
    pipeline = FramePipeline("narrow", remote, detector=Detector(), retry_backoff_seconds=.001)
    pipeline.submit(0, 0, synthetic_jpeg())
    report = pipeline.stop(timeout=5)
    assert report["candidate_selected"] == 1 and report["candidate_deferred"] == 2
    candidate, = [data for _, path, data in remote.events if path.endswith("/observations")]
    assert candidate["track_id"].endswith(":3")
    assert candidate["overlap_detected"] is False
    batch, = [data for _, path, data in remote.events if path.endswith("/track-batches")]
    assert [sample[1] for sample in batch["samples"]] == [1, 2, 3]


def test_search_releases_model_gate_between_reviews():
    from footage_search.live.scheduler import GatedSearchModel

    events = []

    class Gate:
        def __enter__(self):
            events.append("enter")
        def __exit__(self, *_):
            events.append("exit")

    class Model:
        model = "fixture"
        def review_garment(self, *_):
            events.append("review")
        def evaluate(self, *_):
            events.append("evaluate")

    gated = GatedSearchModel(Model(), Gate())
    assert gated.model == "fixture" and not hasattr(gated, "parse")
    gated.review_garment()
    gated.evaluate()
    assert events == ["enter", "review", "exit", "enter", "evaluate", "exit"]
