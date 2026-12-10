"""Live track identity scoped to one persistent detector/tracker generation."""
from __future__ import annotations

import re
from uuid import uuid4


_LEGACY_TRACK_ID = re.compile(r"^(?P<session>[0-9a-f]{32}):(?P<raw>[0-9]+):(?P<timestamp>[0-9]+)$")


class LiveTrackIds:
    """Namespace raw tracker IDs without inventing time-based identity epochs.

    A FramePipeline owns one persistent ByteTrack instance for one live session.
    Session IDs separate recordings, and generation IDs separate any future
    pipeline restart/recovery. A timestamp gap alone is not evidence that a
    continuing tracker ID belongs to a different person.
    """

    def __init__(self, session_id: str, *, generation_id: str | None = None):
        if not session_id:
            raise ValueError("session_id is required")
        self.session_id = str(session_id)
        self.generation_id = str(generation_id or uuid4().hex)

    def for_tracker_id(self, raw_tracker_id: int | str) -> str:
        raw = int(raw_tracker_id)
        # A literal prefix keeps even an all-digit UUID outside the legacy
        # numeric raw-ID/timestamp grammar.
        return f"{self.session_id}:g{self.generation_id}:{raw}"


def legacy_track_alias(session_id: str, track_id: str) -> str | None:
    """Return a search-only alias for strictly recognized pre-generation IDs.

    Older live IDs used ``<session>:<raw ByteTrack ID>:<first-seen ms>``.
    This intentionally does not match the generation-scoped format produced
    by :class:`LiveTrackIds` and must be applied to copied search rows only.
    """
    match = _LEGACY_TRACK_ID.fullmatch(str(track_id))
    if not match or match.group("session") != str(session_id):
        return None
    return f"{session_id}:legacy:{int(match.group('raw'))}"
