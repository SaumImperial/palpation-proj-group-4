import numpy as np

from palpation import config, processing
from tests.helpers import GEOMETRY, make_exam, make_pad, make_samples

REST = 0.0      # filtered files rest at 0 N


def test_glitch_rows_are_removed_and_counted():
    s = make_samples([(0, 100)] * 10)
    s.loc[4, "x1"] = 753.0
    s.loc[7, "z2"] = -668.0
    s.loc[8, "z2"] = -400.0                                  # far away but inside the tracker's range
    clean, n = processing.remove_glitches(s)
    assert n == 2 and len(clean) == 8 and clean["x1"].abs().max() <= config.POSITION_LIMIT_MM


def test_contact_uses_the_force_threshold():
    assert processing.contact_mask([0.0, -0.1, 0.2, 0.3]).tolist() == [False, False, False, True]


def test_raw_force_offset_is_removed():
    # a raw file whose left sensor rests at -1.2 N and right at -0.5 N
    force = [0.0] * 100 + [1.0] * 30 + [0.0] * 30
    s = make_samples([(0, 100)] * 160, np.array(force) - 1.2)
    s["f2"] = -0.5
    proc = processing.process(make_exam(s, force_zeroed=False), GEOMETRY)
    assert np.allclose(proc.force_offset, (-1.2, -0.5))
    assert np.isclose(proc.samples["f1"].max(), 1.0) and proc.samples["contact"].sum() == 30


def test_sensor_that_rezeroes_after_the_start_uses_its_usual_resting_value():
    # rests at -0.4 N for 8 s, then at -1.2 N for the rest of the recording
    force = [-0.4] * 80 + [-1.2] * 300 + [-0.2] * 20
    proc = processing.process(make_exam(make_samples([(0, 100)] * 400, force), force_zeroed=False), GEOMETRY)
    assert abs(proc.force_offset[0] + 1.2) < 0.02
    assert proc.samples["contact"].sum() == 80 + 20              # the start and the 1.0 N press


def test_filtered_files_are_not_zeroed_again():
    proc = processing.process(make_exam(make_samples([(0, 100)] * 50, 1.0)), GEOMETRY)
    assert proc.force_offset == (0.0, 0.0) and np.isclose(proc.samples["f1"].iloc[0], 1.0)


def test_force_spikes_and_their_neighbours_are_dropped():
    force = [1.0] * 20
    force[10] = 115.0                                        # the sensor's typical spike value
    proc = processing.process(make_exam(make_samples([(0, 100)] * 20, force)), GEOMETRY)
    assert proc.n_spikes == 3 and len(proc.samples) == 17 and proc.samples["f1"].max() == 1.0


def test_trim_cuts_waiting_time_but_keeps_margin():
    force = [REST] * 50 + [1.0] * 20 + [REST] * 50            # touch from 5.0 s to 6.9 s
    proc = processing.process(make_exam(make_samples([(0, 100)] * 120, force)), GEOMETRY, trim=True)
    assert abs(proc.duration - (1.9 + 2 * config.TRIM_MARGIN_S)) < 0.11
    assert proc.samples["t"].iloc[0] == 0.0
    untrimmed = processing.process(make_exam(make_samples([(0, 100)] * 120, force)), GEOMETRY)
    assert abs(untrimmed.duration - 11.9) < 1e-6


def test_presses_are_separate_contact_runs():
    force = [REST] * 5 + [0.5] * 5 + [REST] * 5 + [2.5] * 10 + [REST] * 5 + [1.0] * 1 + [REST] * 5
    proc = processing.process(make_exam(make_samples([(0, 100)] * len(force), force)), GEOMETRY)
    assert len(proc.presses) == 2                         # the single-sample blip is ignored
    assert np.isclose(proc.presses[1].peak_force, 2.5) and proc.presses[1].breast == "posZ"
    assert np.isclose(proc.presses[0].t_end - proc.presses[0].t_start, 0.5)


def test_phases_follow_the_breast_being_examined():
    pts = [(0, 100)] * 60 + [(0, 0)] * 10 + [(0, -100)] * 80        # posZ, gap in the middle, negZ
    force = [1.0] * 60 + [REST] * 10 + [1.0] * 80
    proc = processing.process(make_exam(make_samples(pts, force)), GEOMETRY)
    assert [p.breast for p in proc.phases] == ["posZ", "negZ"]
    assert np.isclose(proc.phases[0].t_end, 5.9) and np.isclose(proc.phases[1].t_start, 7.0)


def test_short_stray_does_not_split_a_phase():
    pts = [(0, 100)] * 50 + [(0, -100)] * 5 + [(0, 100)] * 50
    proc = processing.process(make_exam(make_samples(pts)), GEOMETRY)
    assert [p.breast for p in proc.phases] == ["posZ"]


def test_right_hand_counts_too():
    s = make_samples([(250, 0)] * 20, force=REST)          # left hand parked, no force
    s["x2"], s["z2"], s["f2"] = 0.0, -100.0, 1.8
    proc = processing.process(make_exam(s), GEOMETRY)
    assert proc.samples["contact"].all() and (proc.samples["breast"] == "negZ").all()
    assert np.isclose(proc.samples["force"].iloc[0], 1.8)


def test_force_levels():
    assert [processing.force_level(f) for f in (0.1, 0.5, 1.0, 2.5)] == ["none", "light", "medium", "deep"]


def test_pad_baseline_is_removed_and_maps_add_up():
    # one sensor pressed for 2.0 s (frames 60-79) of a 10 s recording
    pad, _ = make_pad(100, press_frames=range(60, 80))
    proc = processing.process(make_exam(make_samples([(0, 100)] * 100, force=REST)), GEOMETRY)
    out = processing.process_pad(pad, proc.samples)
    assert np.allclose(out.baseline, 0.001)
    assert out.frames[10].max() == 0 and np.isclose(out.frames[70, 2, 3], 0.003)
    assert np.isclose(out.peak_map[2, 3], 0.003) and np.count_nonzero(out.peak_map) == 1
    assert abs(out.contact_map[2, 3] - 2.0) < 0.21          # smoothing blurs each end by one frame
    assert abs(out.pressure_map[2, 3] - 0.003 * 2.0) < 1e-6  # but the total is kept
    assert out.contact[70] and not out.contact[10]


def test_pad_follows_trimming_and_glitch_removal():
    force = [REST] * 50 + [1.0] * 20 + [REST] * 30
    samples = make_samples([(0, 100)] * 100, force)
    samples.loc[55, "x1"] = 900.0                           # a glitch row inside the press
    pad, _ = make_pad(100, press_frames=range(50, 70))
    proc = processing.process(make_exam(samples), GEOMETRY, trim=True)
    out = processing.process_pad(pad, proc.samples)
    assert len(out.frames) == len(proc.samples)
    pressed = proc.samples["contact"].to_numpy()
    assert (out.frames[pressed, 2, 3] > 0).all()
