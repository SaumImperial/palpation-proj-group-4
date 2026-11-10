import numpy as np

from api import config, processing
from tests.helpers import GEOMETRY, make_exam, make_pad, make_samples


def test_glitch_rows_are_removed_and_counted():
    s = make_samples([(0, 100)] * 10)
    s.loc[4, "x1"] = 753.0
    s.loc[7, "z2"] = -668.0
    clean, n = processing.remove_glitches(s)
    assert n == 2 and len(clean) == 8
    assert clean["x1"].abs().max() <= config.POSITION_LIMIT_MM


def test_contact_uses_the_force_threshold():
    assert processing.contact_mask([0.02, -0.01, 0.079, 0.2]).tolist() == [False, False, False, True]


def test_trim_cuts_waiting_time_but_keeps_margin():
    # touching from 5.0 s to 6.9 s
    force = [0.02] * 50 + [0.5] * 20 + [0.02] * 50
    exam = make_exam(make_samples([(0, 100)] * 120, force))
    trimmed = processing.process(exam, GEOMETRY, trim=True)
    assert abs(trimmed.duration - (1.9 + 2 * config.TRIM_MARGIN_S)) < 0.11
    assert trimmed.samples["t"].iloc[0] == 0.0
    untrimmed = processing.process(exam, GEOMETRY)
    assert abs(untrimmed.duration - 11.9) < 1e-6


def test_presses_are_separate_contact_runs():
    # the single-sample blip near the end is too short to count
    force = [0.02] * 5 + [0.2] * 5 + [0.02] * 5 + [0.9] * 10 + [0.02] * 5 + [0.5] * 1 + [0.02] * 5
    proc = processing.process(make_exam(make_samples([(0, 100)] * len(force), force)), GEOMETRY)
    assert len(proc.presses) == 2
    assert np.isclose(proc.presses[1].peak_force, 0.9) and proc.presses[1].breast == "posZ"
    assert np.isclose(proc.presses[0].t_end - proc.presses[0].t_start, 0.5)


def test_phases_follow_the_breast_being_examined():
    points = [(0, 100)] * 60 + [(0, 0)] * 10 + [(0, -100)] * 80
    force = [0.5] * 60 + [0.02] * 10 + [0.5] * 80
    proc = processing.process(make_exam(make_samples(points, force)), GEOMETRY)
    assert [p.breast for p in proc.phases] == ["posZ", "negZ"]
    assert np.isclose(proc.phases[0].t_end, 5.9) and np.isclose(proc.phases[1].t_start, 7.0)


def test_short_stray_does_not_split_a_phase():
    points = [(0, 100)] * 50 + [(0, -100)] * 5 + [(0, 100)] * 50
    proc = processing.process(make_exam(make_samples(points)), GEOMETRY)
    assert [p.breast for p in proc.phases] == ["posZ"]


def test_right_hand_counts_too():
    s = make_samples([(250, 0)] * 20, force=0.02)
    s["x2"], s["z2"], s["f2"] = 0.0, -100.0, 0.7
    proc = processing.process(make_exam(s), GEOMETRY)
    assert proc.samples["contact"].all() and (proc.samples["breast"] == "negZ").all()
    assert np.isclose(proc.samples["force"].iloc[0], 0.7)


def test_force_levels():
    levels = [processing.force_level(f) for f in (0.02, 0.1, 0.4, 0.9)]
    assert levels == ["none", "light", "medium", "deep"]


def test_pad_baseline_is_removed_and_maps_add_up():
    # 6 s of nothing, then one sensor pressed for 2.0 s
    pad, _ = make_pad(100, press_frames=range(60, 80))
    proc = processing.process(make_exam(make_samples([(0, 100)] * 100, force=0.02)), GEOMETRY)
    out = processing.process_pad(pad, proc.samples)
    assert np.allclose(out.baseline, 20)
    assert out.frames[10].max() == 0 and out.frames[70, 2, 3] == 40
    assert out.peak_map[2, 3] == 40 and np.count_nonzero(out.peak_map) == 1
    # smoothing blurs each end by one frame but keeps the total
    assert abs(out.contact_map[2, 3] - 2.0) < 0.21
    assert abs(out.pressure_map[2, 3] - 40 * 2.0) < 1e-3
    assert out.contact[70] and not out.contact[10]


def test_pad_follows_trimming_and_glitch_removal():
    force = [0.02] * 50 + [0.5] * 20 + [0.02] * 30
    samples = make_samples([(0, 100)] * 100, force)
    samples.loc[55, "x1"] = 900.0       # a glitch row inside the press
    pad, _ = make_pad(100, press_frames=range(50, 70))
    proc = processing.process(make_exam(samples), GEOMETRY, trim=True)
    out = processing.process_pad(pad, proc.samples)
    assert len(out.frames) == len(proc.samples)
    pressed = proc.samples["contact"].to_numpy()
    assert (out.frames[pressed, 2, 3] > 0).all()
