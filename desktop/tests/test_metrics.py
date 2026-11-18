import numpy as np

from palpation import io, metrics, processing
from tests.helpers import GEOMETRY, make_exam, make_samples, raster


def run(points, force=1.0, **kw):
    proc = processing.process(make_exam(make_samples(points, force), **kw), GEOMETRY)
    return metrics.compute_metrics(proc, GEOMETRY)


def test_top_half_only_reports_bottom_half_missed():
    m = run(raster(-60, -8, 40, 160))                    # upper half (towards the head) of posZ
    assert m["coverage_posZ_upper_outer_pct"] > 95 and m["coverage_posZ_upper_inner_pct"] > 95
    assert m["coverage_posZ_lower_outer_pct"] < 12 and m["coverage_posZ_lower_inner_pct"] < 12
    assert 45 < m["coverage_posZ_pct"] < 60
    assert m["coverage_negZ_pct"] == 0
    assert 22 < m["coverage_total_pct"] < 30
    tips = " ".join(metrics.feedback(m, GEOMETRY))
    assert "lower outer and lower inner" in tips and "right breast was barely examined" in tips


def test_full_sweep_covers_everything():
    m = run(raster(-60, 60, 40, 160) + raster(-60, 60, -160, -40))
    assert m["coverage_total_pct"] > 99


def test_no_contact_means_zero_everything():
    m = run([(0, 100)] * 30, force=0.0)
    assert m["coverage_total_pct"] == 0 and m["contact_time_s"] == 0 and m["mean_force"] == 0
    assert np.isnan(m["lump1_first_s"])
    assert metrics.feedback(m, GEOMETRY) == ["No contact with the model was detected in this recording."]


def test_pressure_shares_and_mean():
    force = [0.0] * 10 + [0.5] * 20 + [1.0] * 10 + [2.5] * 10
    m = run([(0, 100)] * 50, force)
    assert np.isclose(m["duration_s"], 4.9) and np.isclose(m["contact_time_s"], 4.0)
    assert (round(m["light_pct"]), round(m["medium_pct"]), round(m["deep_pct"])) == (50, 25, 25)
    assert np.isclose(m["mean_force"], (0.5 * 20 + 1.0 * 10 + 2.5 * 10) / 40)
    assert np.isclose(m["peak_force"], 2.5)


def test_time_per_quadrant():
    # 2 s upper outer of posZ (x < 0, z > 100), then 3 s lower inner (x > 0, z < 100)
    m = run([(-20, 120)] * 20 + [(20, 80)] * 30)
    assert np.isclose(m["time_posZ_upper_outer_s"], 2.0) and np.isclose(m["time_posZ_lower_inner_s"], 3.0)
    assert m["time_posZ_upper_inner_s"] == 0 and m["time_negZ_upper_outer_s"] == 0


def test_outer_is_mirrored_on_the_other_breast():
    m = run([(-20, -120)] * 10)                          # further from the midline on negZ
    assert np.isclose(m["time_negZ_upper_outer_s"], 1.0)


def test_lump_times():
    # 1 s waiting, 2 s pressing far from lumps, 1.5 s on lump 1; lump 2 never visited
    pts = [(0, 100)] * 10 + [(0, 140)] * 20 + [(-20, 100)] * 15
    force = [0.0] * 10 + [1.0] * 20 + [1.8] * 15
    m = run(pts, force)
    assert np.isclose(m["lump1_near_s"], 1.5) and np.isclose(m["lump1_first_s"], 2.0)
    assert np.isclose(m["lump1_peak_force"], 1.8)
    assert m["lump2_near_s"] == 0 and np.isnan(m["lump2_first_s"])
    assert "never pressed over lump 2" in " ".join(metrics.feedback(m, GEOMETRY))


def test_dwell_and_first_touch_grids():
    grid = metrics.CoverageGrid(GEOMETRY)
    proc = processing.process(make_exam(make_samples([(0, 100)] * 10 + [(0, 60)] * 10)), GEOMETRY)
    dwell, first = grid.dwell(proc.samples), grid.first_touch(proc.samples)
    ix, iz = np.argmin(abs(grid.xs - 0)), np.argmin(abs(grid.zs - 100))
    assert np.isclose(dwell[ix, iz], 1.0) and first[ix, iz] == 0.0
    iz2 = np.argmin(abs(grid.zs - 60))
    assert np.isclose(first[ix, iz2], 1.0)
    assert np.isinf(first[0, 0]) and dwell[0, 0] == 0


def test_catalogue_matches_metrics():
    m = run([(0, 100)] * 10)
    assert {i.key for i in metrics.metric_catalogue(GEOMETRY)} == set(m)


def test_feature_table_and_group_averages_on_real_data():
    import pytest
    from palpation import config
    if not (io.default_data_folder() / config.VERSIONS_PARENT).is_dir():
        pytest.skip("the study data is not in data/real on this computer")
    data = io.load_dataset(io.default_data_folder(), "raw")
    table = metrics.feature_table(data)
    assert len(table) == 14 and table["coverage_total_pct"].between(0, 100).all()
    assert (table["peak_force"] <= config.FORCE_SPIKE_N).all()
    # no experience labels in the study data yet, so there is no senior average
    assert set(metrics.group_means(table, "level").index) == {"unknown"}
    assert metrics.reference_average(table, "senior") is None
    # the clearest examination covers far more than the subject whose finger sensors failed
    row = table.set_index("exam_id")
    assert row.loc["ID014", "coverage_total_pct"] > 80 > row.loc["ID016", "coverage_total_pct"]
