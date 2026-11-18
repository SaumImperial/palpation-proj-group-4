from datetime import date

import numpy as np
import pytest

from app.data import io as data_io
from app.data.models import Participant


@pytest.mark.parametrize(
    "call",
    [
        lambda: data_io.parse_session("x.csv", Participant("P1", "student", "novice")),
        lambda: data_io.load_metadata("metadata.csv"),
        lambda: data_io.validate(None),
        lambda: data_io.ingest("x.csv", "metadata.csv", "processed"),
        lambda: data_io.load_session("S1", "processed"),
        lambda: data_io.list_sessions("metadata.csv", "processed"),
    ],
    ids=["parse_session", "load_metadata", "validate", "ingest", "load_session", "list_sessions"],
)
def test_stub_raises_not_implemented(call):
    with pytest.raises(NotImplementedError):
        call()


def test_format_constants_match_real_files():
    assert data_io.N_TRACKER_COLUMNS == 17
    assert data_io.N_PAD_COLUMNS == 44 * 52
