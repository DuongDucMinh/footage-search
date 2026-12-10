"""Offline checks for actionable diagnostics without provisioning or inference."""
import importlib.util
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError


spec = importlib.util.spec_from_file_location("check_live", Path(__file__).parents[1] / "scripts/check-live.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_preflight_distinguishes_missing_config_refused_timeout_and_wrong_service():
    assert "LIVE_BACKEND_URL" in check.check_backend(None)[1]

    def refused(*args, **kwargs):
        raise URLError(ConnectionRefusedError())

    def timed_out(*args, **kwargs):
        raise URLError(TimeoutError())

    assert "Cổng chưa lắng nghe" in check.check_backend("http://localhost:1", opener=refused)[1]
    assert "hết thời gian" in check.check_backend("http://localhost:1", opener=timed_out)[1]
    assert "profile cloud" in check.check_backend("http://localhost:1", opener=lambda *a, **kw: BytesIO(b'{"role":"local"}'))[1]


def test_preflight_authentication_capacity_and_no_inference():
    paths = []

    def backend(request, **kwargs):
        paths.append(request.full_url)
        assert request.get_header("Authorization") == "Bearer synthetic-test-token"
        return BytesIO(b'{"role":"cloud","enabled":true,"protocol_version":2,"free_bytes":90,"min_free_bytes":100}')

    ok, message = check.check_backend("http://localhost:1", opener=backend, token="synthetic-test-token")
    assert not ok and "dung lượng" in message
    assert paths == ["http://localhost:1/api/live/config"]

    def model(request, **kwargs):
        paths.append(request.full_url)
        return BytesIO(b'{"models":[{"name":"qwen-test"}]}')

    assert check.check_model("http://localhost:2", "qwen-test", opener=model)[0]
    assert not check.check_model("http://localhost:2", "missing", opener=model)[0]
    assert all("/api/chat" not in path for path in paths)


def test_preflight_http_auth_error_is_different_from_unreachable_service():
    def denied(request, **kwargs):
        raise HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    ok, message = check.check_backend("http://localhost:1", opener=denied)
    assert not ok and "LIVE_BACKEND_TOKEN" in message


def test_preflight_requires_updated_cloud_api_before_claiming_ready():
    def legacy(*args, **kwargs):
        return BytesIO(b'{"role":"cloud","enabled":true}')

    ok, message = check.check_backend("http://localhost:1", opener=legacy)
    assert not ok and "cần cập nhật source" in message

    def current(*args, **kwargs):
        return BytesIO(b'{"role":"cloud","enabled":true,"protocol_version":2}')

    assert check.check_backend("http://localhost:1", opener=current)[0]
