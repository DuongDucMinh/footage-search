from fastapi.testclient import TestClient

from footage_search.app import create_app
from footage_search.storage import Store


def test_clip_list_names_known_cameras_in_an_existing_library(tmp_path):
    store = Store(tmp_path)
    sources = [
        ("admin", "G329", "Cầu thang trong nhà"),
        ("bus", "G507", "Phòng chờ"),
        ("school", "G336", "Đường vòng sân trường"),
        ("school", "G421", "Sảnh trong nhà"),
        ("school", "G639", "Lối đi cạnh tòa nhà"),
        ("annex", "G421", None),
    ]
    for index, (area, camera, _) in enumerate(sources):
        store.add(str(index), area, camera, f"clip-{index}.mp4", None, "sources/original.mp4")
    with store.connect() as db:
        db.execute("DROP TABLE camera_names")

    with TestClient(create_app(root=tmp_path, worker=False)) as client:
        response = client.get("/api/clips")
    assert response.status_code == 200
    actual = {row["clip_id"]: (row["area"], row["camera"], row["camera_name"]) for row in response.json()}
    assert actual == {str(index): expected for index, expected in enumerate(sources)}


def test_upload_saves_camera_name_for_its_scope_and_keeps_it_without_a_name(tmp_path):
    app = create_app(root=tmp_path, worker=False)
    with TestClient(app) as client:
        for area, name in (("school", "  Cổng phụ  "), ("school", ""), ("annex", "")):
            response = client.post(
                "/api/clips",
                files={"file": ("sample.mp4", b"video")},
                data={"area": area, "camera": "G421", "camera_name": name},
            )
            assert response.status_code == 202
        response = client.post(
            "/api/clips",
            files={"file": ("sample.mp4", b"video")},
            data={"area": "school", "camera": "G421", "camera_name": "a" * 101},
        )
        assert response.status_code == 422

    with TestClient(create_app(root=tmp_path, worker=False)) as client:
        rows = client.get("/api/clips").json()
    assert [(row["area"], row["camera"], row["camera_name"]) for row in rows] == [
        ("annex", "G421", None),
        ("school", "G421", "Cổng phụ"),
        ("school", "G421", "Cổng phụ"),
    ]
