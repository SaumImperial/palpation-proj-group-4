"""Module A: data layer. Raw files -> validated, typed Session objects."""

from .io import (
    N_PAD_COLUMNS,
    N_TRACKER_COLUMNS,
    ingest,
    list_sessions,
    load_lumps,
    load_metadata,
    load_session,
    parse_session,
    validate,
)
from .models import FINGER_NAMES, N_FINGERS, NAVEL_MM, LayoutV1, Lump, Participant, SensorLayout, Session

__all__ = [
    "FINGER_NAMES",
    "N_FINGERS",
    "NAVEL_MM",
    "N_PAD_COLUMNS",
    "N_TRACKER_COLUMNS",
    "LayoutV1",
    "Lump",
    "Participant",
    "SensorLayout",
    "Session",
    "ingest",
    "list_sessions",
    "load_lumps",
    "load_metadata",
    "load_session",
    "parse_session",
    "validate",
]
