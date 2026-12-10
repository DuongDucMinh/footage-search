"""A full recording is streamed through the local proxy, never buffered as one blob."""
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError

from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.live.local import LiveRemote
from fixture_data import FixtureEngine


def test_continuous_video_proxy_streams_bounded_reads_and_preserves_range(tmp_path, monkeypatch):
    payload = b"synthetic mp4 bytes" * 40_000

    class Upstream:
        status = 206

        def __init__(self):
            self.headers = Message()
            for name, value in {"Content-Type": "video/mp4", "Content-Length": str(len(payload)),
                                "Content-Range": f"bytes 0-{len(payload)-1}/{len(payload)}",
                                "Accept-Ranges": "bytes", "ETag": '"pinned-version"',
                                "X-Video-Through-Ms": "6000"}.items():
                self.headers[name] = value
            self.body = BytesIO(payload)
            self.reads = []
            self.closed = False

        def read(self, amount):
            assert amount > 0, "proxy attempted to read the full recording into RAM"
            self.reads.append(amount)
            return self.body.read(amount)

        def close(self):
            self.closed = True

    upstream = Upstream()
    requests = []

    def open_media(request, timeout):
        requests.append((request, timeout))
        return upstream

    monkeypatch.setattr("footage_search.live.local.urllib.request.urlopen", open_media)
    remote = LiveRemote("http://fixture.invalid", "synthetic-token")
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=remote)
    with TestClient(app) as client:
        response = client.get("/api/live/sessions/fixture/video?through_ms=6000",
                              headers={"Range": "bytes=0-", "If-Range": '"pinned-version"'})
    assert response.status_code == 206
    assert response.content == payload
    assert response.headers["Content-Range"] == f"bytes 0-{len(payload)-1}/{len(payload)}"
    assert response.headers["ETag"] == '"pinned-version"'
    assert response.headers["X-Video-Through-Ms"] == "6000"
    assert upstream.reads and max(upstream.reads) <= 256 * 1024
    assert upstream.closed
    request, timeout = requests[0]
    assert request.full_url.endswith("/api/live/sessions/fixture/video?through_ms=6000")
    assert request.get_header("Range") == "bytes=0-"
    assert request.get_header("If-range") == '"pinned-version"'
    assert request.get_header("Authorization") == "Bearer synthetic-token"


def test_video_proxy_preserves_unsatisfied_range_header(tmp_path, monkeypatch):
    def rejected(request, timeout):
        headers = Message()
        headers["Content-Range"] = "bytes */123"
        raise HTTPError(request.full_url, 416, "Invalid Range", headers,
                        BytesIO(b'{"detail":"Invalid Range"}'))

    monkeypatch.setattr("footage_search.live.local.urllib.request.urlopen", rejected)
    app = create_app(tmp_path, FixtureEngine(), worker=False, live_backend=LiveRemote("http://fixture.invalid"))
    with TestClient(app) as client:
        response = client.get("/api/live/sessions/fixture/video?through_ms=6000",
                              headers={"Range": "bytes=999-"})
    assert response.status_code == 416
    assert response.headers["Content-Range"] == "bytes */123"
