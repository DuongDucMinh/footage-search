import re

from fastapi.testclient import TestClient

import footage_search.app as web_app


def test_intro_and_search_load_versioned_assets_in_dependency_order(tmp_path):
    with TestClient(web_app.create_app(tmp_path, worker=False)) as client:
        html = client.get("/").text
        assets = re.findall(r'"/static/([^"]+\?v=[a-f0-9]+)"', html)
        names = [asset.split("?")[0] for asset in assets]
        assert {"style.css", "landing.css", "app.js"}.issubset(names)
        for script in ("landing.js", "roi.js", "result-timeline.js", "live-thumbnails.js"):
            assert names.index(script) < names.index("app.js")
        for asset in assets:
            response = client.get(f"/static/{asset}")
            assert response.status_code == 200
            assert response.content == (web_app.STATIC / asset.split("?")[0]).read_bytes()


def test_homepage_refreshes_asset_urls_when_contents_change(tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_bytes((web_app.STATIC / "index.html").read_bytes())
    stylesheet = static / "style.css"
    stylesheet.write_bytes(b"body { color: tan; }")
    (static / "app.js").write_bytes(b"console.log('loaded');")
    monkeypatch.setattr(web_app, "STATIC", static)

    with TestClient(web_app.create_app(tmp_path / "data", worker=False)) as client:
        initial = client.get("/")
        assert initial.status_code == 200
        assert initial.headers["cache-control"] == "no-cache"
        asset_pattern = r'"/static/(style\.css|app\.js)\?v=([a-f0-9]+)"'
        initial_versions = dict(re.findall(asset_pattern, initial.text))
        assert set(initial_versions) == {"style.css", "app.js"}
        assert client.get(f"/static/style.css?v={initial_versions['style.css']}").content == stylesheet.read_bytes()

        stylesheet.write_bytes(b"body { color: red; }")
        updated = client.get("/")
        updated_versions = dict(re.findall(asset_pattern, updated.text))
        assert updated_versions["style.css"] != initial_versions["style.css"]
        assert updated_versions["app.js"] == initial_versions["app.js"]
        assert client.get(f"/static/style.css?v={updated_versions['style.css']}").content == stylesheet.read_bytes()
