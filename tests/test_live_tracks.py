from footage_search.live.tracks import LiveTrackIds, legacy_track_alias


def test_live_identity_is_stable_for_raw_tracker_id_within_generation():
    tracks = LiveTrackIds("a" * 32, generation_id="b" * 32)
    assert tracks.for_tracker_id(1) == tracks.for_tracker_id("1")
    assert tracks.for_tracker_id(1) != tracks.for_tracker_id(2)


def test_new_pipeline_generation_does_not_merge_identity():
    first = LiveTrackIds("a" * 32, generation_id="b" * 32)
    recovered = LiveTrackIds("a" * 32, generation_id="c" * 32)
    assert first.for_tracker_id(1) != recovered.for_tracker_id(1)


def test_numeric_generation_cannot_be_mistaken_for_a_legacy_track():
    session = "a" * 32
    tracks = LiveTrackIds(session, generation_id="1" * 32)
    assert legacy_track_alias(session, tracks.for_tracker_id(7)) is None


def test_legacy_alias_is_strictly_scoped_to_session_and_raw_id():
    session = "a" * 32
    first_epoch = f"{session}:7:255"
    second_epoch = f"{session}:7:1322"
    assert legacy_track_alias(session, first_epoch) == f"{session}:legacy:7"
    assert legacy_track_alias(session, second_epoch) == f"{session}:legacy:7"
    assert legacy_track_alias(session, f"{session}:8:1322") == f"{session}:legacy:8"
    assert legacy_track_alias("c" * 32, first_epoch) is None
    assert legacy_track_alias(session, f"{session}:b" * 32 + ":7") is None
    assert legacy_track_alias(session, "not-an-old-track-id") is None
