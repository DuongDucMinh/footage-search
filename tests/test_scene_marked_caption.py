import base64
from threading import Event
import json
import sys
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from footage_search.models import Ollama
from footage_search.storage import Store
from footage_search.worker import _encode_marked_scene, process
from fixture_data import encode_fixture


class _Tensor(list):
    def int(self):
        return self

    def cpu(self):
        return self

    def tolist(self):
        return list(self)


class _Detector:
    def __init__(self, _weights):
        pass

    def track(self, _frame, **_kwargs):
        return [SimpleNamespace(boxes=SimpleNamespace(
            id=_Tensor([9]), xyxy=_Tensor([[20, 20, 180, 100]]),
        ))]


class _Model:
    model = "fixture-vlm"

    def __init__(self):
        self.crop_calls = []
        self.context_calls = []

    def caption_variant(self, crop, style):
        self.crop_calls.append((crop, style))
        return "The person is wearing black pants."

    def caption_scene_marked(self, scene, crop, style):
        self.context_calls.append((scene, crop, style))
        return "The person is wearing black pants."


def _run(tmp_path, monkeypatch, context="crop", *, style="free_target", fail_scene=False):
    weights = tmp_path / "fixture.pt"
    weights.touch()
    monkeypatch.setenv("FOOTAGE_DETECTOR", str(weights))
    monkeypatch.setenv("FOOTAGE_DEVICE", "cpu")
    monkeypatch.setenv("FOOTAGE_CAPTION_STYLE", style)
    monkeypatch.setenv("FOOTAGE_CAPTION_CONTEXT", context)
    monkeypatch.setenv("FOOTAGE_CAPTION_INTERVAL", "60")
    monkeypatch.setenv("FOOTAGE_SEARCH_METHOD", "bm25")
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=_Detector))
    if fail_scene:
        monkeypatch.setattr("footage_search.worker._encode_marked_scene", lambda *_: None)
    store = Store(tmp_path)
    encode_fixture(tmp_path / "test.mp4", "green")
    store.add("scene-test", "Mall", "Mall1", "test.mp4", None, "test.mp4")
    job = store.claim()
    model = _Model()
    process(store, model, job, Event())
    trace = json.loads((tmp_path / "traces.jsonl").read_text())
    return model, trace


def test_default_caption_context_keeps_crop_only(tmp_path, monkeypatch):
    model, trace = _run(tmp_path, monkeypatch)
    assert model.context_calls == []
    assert len(model.crop_calls) == 1
    assert trace["settings"]["caption_context"] == "crop"
    assert trace["counts"]["caption_context_fallbacks"] == 0


def test_scene_marked_opt_in_sends_scene_then_target_crop(tmp_path, monkeypatch):
    model, trace = _run(tmp_path, monkeypatch, "scene_marked")
    assert model.crop_calls == []
    assert len(model.context_calls) == 1
    scene, crop, style = model.context_calls[0]
    scene_image = cv2.imdecode(np.frombuffer(base64.b64decode(scene), dtype=np.uint8), cv2.IMREAD_COLOR)
    crop_image = cv2.imdecode(np.frombuffer(base64.b64decode(crop), dtype=np.uint8), cv2.IMREAD_COLOR)
    assert scene_image is not None and crop_image is not None
    # The target rectangle is green and the context frame is larger than the target crop.
    assert np.any((scene_image[:, :, 1] > 180) & (scene_image[:, :, 0] < 80) & (scene_image[:, :, 2] < 80))
    assert scene_image.shape[0] > crop_image.shape[0]
    assert style == "free_target"
    assert trace["settings"]["caption_context"] == "scene_marked"


def test_scene_marked_encoding_failure_falls_back_to_crop(tmp_path, monkeypatch):
    model, trace = _run(tmp_path, monkeypatch, "scene_marked", fail_scene=True)
    assert model.context_calls == []
    assert len(model.crop_calls) == 1
    assert trace["counts"]["caption_context_fallbacks"] == 1


def test_scene_marked_model_call_sends_two_ordered_images(monkeypatch):
    model = Ollama()
    calls = []
    monkeypatch.setattr(model, "chat", lambda system, prompt, schema, images=(), **kwargs:
                        calls.append((system, prompt, schema, list(images), kwargs)) or "caption")
    assert model.caption_scene_marked("marked-scene", "target-crop", "free_target") == "caption"
    system, prompt, schema, images, kwargs = calls[0]
    assert images == ["marked-scene", "target-crop"]
    assert "green rectangle" in system
    assert "Never transfer" in system
    assert schema is None and kwargs == {}


def test_scene_marked_rejects_unvalidated_caption_schema():
    with pytest.raises(ValueError, match="supports only free_target"):
        Ollama().caption_scene_marked("scene", "crop", "json")


def test_marked_scene_encoding_failure_returns_none():
    frame = np.zeros((32, 64, 3), dtype=np.uint8)
    assert _encode_marked_scene(frame, (1, 1, 20, 20), SimpleNamespace(error=RuntimeError)) is None
