from api.data import io as data_io


def test_format_constants_match_real_files():
    assert data_io.N_TRACKER_COLUMNS == 17
    assert data_io.N_PAD_COLUMNS == 44 * 52
    assert "notes" in data_io.METADATA_COLUMNS and "video_file" in data_io.METADATA_COLUMNS
