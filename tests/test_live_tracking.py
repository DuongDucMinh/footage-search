"""Synthetic contract tests for caption-independent live bbox batches."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from footage_search.live.routes import register_cloud_routes
from footage_search.live.store import LiveStore
from fixture_data import FixtureEngine


def tracking_app(tmp_path):
    store = LiveStore(tmp_path)
    app = FastAPI()
    register_cloud_routes(app, FixtureEngine(), tmp_path, store=store)
    return app, store


def test_tracking_batches_are_compressed_idempotent_and_version_pinned(tmp_path):
    app, store = tracking_app(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    generation = "a" * 32
    route = f"/internal/live/sessions/{session_id}/track-batches"
    empty = {"generation_id":generation,"batch_seq":0,"start_ms":0,"through_ms":900,"samples":[]}
    sample_batch = {"generation_id":generation,"batch_seq":1,"start_ms":1000,"through_ms":1500,
                    "samples":[[1200,7,10000,20000,50000,60000],
                               [1300,8,9000,18000,51000,62000]]}

    with TestClient(app) as client:
        empty_ack = client.post(route,json=empty)
        assert empty_ack.status_code == 200, empty_ack.text
        assert empty_ack.json() == {"duplicate":False,"batch_seq":0,"track_version":1,
                                    "track_through_ms":900,"accepted_samples":0,
                                    "kind":"capture","complete":False}
        assert client.post(route,json=empty).json()["duplicate"] is True
        assert client.post(route,json={**empty,"through_ms":901}).status_code == 409
        assert client.post(route,json={**sample_batch,"batch_seq":2}).status_code == 409

        committed = client.post(route,json=sample_batch)
        assert committed.status_code == 200, committed.text
        assert committed.json()["track_version"] == 2
        assert client.post(route,json=sample_batch).json()["duplicate"] is True

        track_id = f"{session_id}:g{generation}:7"
        url = f"/api/live/sessions/{session_id}/tracking"
        current = client.get(url,params={"track_id":track_id})
        assert current.status_code == 200, current.text
        payload = current.json()
        assert payload["track_id"] == track_id
        assert payload["generation_id"] == generation
        assert payload["track_version"] == 2
        assert payload["track_through_ms"] == 1500
        assert payload["kind"] == "capture" and payload["complete"] is False
        assert payload["max_gap_ms"] == 500
        assert payload["samples"] == [{"offset_ms":1200,"track_id":track_id,
            "bbox":[0.15259,0.30518,0.762951,0.915541]}]

        frozen = client.get(url,params={"track_id":track_id,"track_version":1})
        assert frozen.status_code == 200
        assert frozen.json()["track_through_ms"] == 900
        assert frozen.json()["samples"] == []
        assert frozen.json()["complete"] is False
        ranged = client.get(url,params={"track_id":track_id,"start_ms":1201})
        assert ranged.status_code == 200 and ranged.json()["samples"] == []
        assert client.get(url,params={"track_id":track_id,"track_version":3}).status_code == 409


def test_tracking_rejects_bad_scope_bbox_order_and_legacy_track_ids(tmp_path):
    app, store = tracking_app(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    generation = "b" * 32
    route = f"/internal/live/sessions/{session_id}/track-batches"
    bad_bbox = {"generation_id":generation,"batch_seq":0,"start_ms":0,"through_ms":20,
                "samples":[[10,1,40000,0,30000,100]]}
    with TestClient(app) as client:
        assert client.post(route,json=bad_bbox).status_code == 422
        assert client.post(route,json={**bad_bbox,"samples":[]}).status_code == 200
        legacy = f"{session_id}:7:255"
        missing = client.get(f"/api/live/sessions/{session_id}/tracking",params={"track_id":legacy})
        assert missing.status_code == 404
        wrong_session = f"{'c'*32}:g{generation}:1"
        assert client.get(f"/api/live/sessions/{session_id}/tracking",
                          params={"track_id":wrong_session}).status_code == 404


def test_stopped_backfill_revision_maps_only_unique_rechecked_evidence_anchor(tmp_path):
    app, store = tracking_app(tmp_path)
    session_id = store.create("school", "G001")["session_id"]
    evidence_unique, evidence_ambiguous = "legacy-unique", "legacy-ambiguous"
    unique_old_id = f"{session_id}:7:1200"
    ambiguous_old_id = f"{session_id}:8:3200"
    store.commit_segment(session_id,0,b"synthetic contiguous media",0,5000)
    store.open_window(session_id,0,0,5000)
    for evidence_id,track_id,offset in ((evidence_unique,unique_old_id,1200),
                                        (evidence_ambiguous,ambiguous_old_id,3200)):
        store.publish_observation(session_id,{
            "evidence_id":evidence_id,"track_id":track_id,"offset_ms":offset,
            "caption":"synthetic legacy caption","crop_jpeg":b"crop","scene_jpeg":b"scene",
            "bbox":[.1,.1,.5,.8],"window_seq":0,"overlap_detected":True,
        })
    store.close_window(session_id,0)
    store.stop(session_id)

    app, store = app, store
    generation="d"*32
    def q(value): return round(value*65535)
    target=[q(.1),q(.1),q(.5),q(.8)]
    separate=[q(.7),q(.1),q(.9),q(.8)]
    overlapping=[q(.1),q(.1),q(.5),q(.8)]
    batch_url=f"/internal/live/sessions/{session_id}/track-batches"
    with TestClient(app) as client:
        # A backfill may append only after the source session has stopped.
        first=client.post(batch_url,json={"generation_id":generation,"batch_seq":0,
            "start_ms":1000,"through_ms":1200,"kind":"backfill","samples":[
                [1200,7,*target],[1200,70,*separate]]})
        assert first.status_code==200,first.text
        final=client.post(batch_url,json={"generation_id":generation,"batch_seq":1,
            "start_ms":3000,"through_ms":3200,"kind":"backfill","samples":[
                [3200,8,*overlapping],[3200,80,*overlapping]]})
        assert final.status_code==200,final.text
        early=client.post(batch_url,json={"generation_id":generation,"batch_seq":2,
            "start_ms":4000,"through_ms":4100,"kind":"backfill","final":True,"samples":[]})
        assert early.status_code==409
        complete=client.post(batch_url,json={"generation_id":generation,"batch_seq":2,
            "start_ms":4000,"through_ms":4800,"kind":"backfill","final":True,"samples":[]})
        assert complete.status_code==200,complete.text
        assert complete.json()["complete"] is True
        mapping=client.post(f"/internal/live/sessions/{session_id}/tracking-backfill-map",json={
            "generation_id":generation,"evidence_ids":[evidence_unique,evidence_ambiguous],
            "legacy_recheck":True})
        assert mapping.status_code==200,mapping.text
        payload=mapping.json()
        assert [row["evidence_id"] for row in payload["mapped"]]==[evidence_unique]
        mapped=payload["mapped"][0]
        assert mapped["track_id"]==f"{session_id}:g{generation}:7"
        assert mapped["provenance"]=="legacy_overlap_unknown_rechecked"
        assert payload["unmapped"]==[{"evidence_id":evidence_ambiguous,"reason":"ambiguous_bbox_anchor"}]

        # Resolved bbox samples use the mapped generation ID, not the old alias.
        detail=client.get(f"/api/live/sessions/{session_id}/tracking",params={
            "track_id":unique_old_id,"evidence_id":evidence_unique,"track_version":3})
        assert detail.status_code==200,detail.text
        tracking=detail.json()
        assert tracking["source_track_id"]==unique_old_id
        assert tracking["track_id"]==mapped["track_id"]
        assert tracking["anchor"]["provenance"]=="legacy_overlap_unknown_rechecked"
        assert tracking["samples"]==[{"offset_ms":1200,"track_id":mapped["track_id"],
                                      "bbox":[round(v/65535,6) for v in target]}]
