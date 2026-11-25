"""PDF report for an examination: summary and checklist, maps, and a timeline. Drawn with matplotlib; no UI imports."""

from __future__ import annotations

import math
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap, ListedColormap
from matplotlib.patches import Circle, FancyBboxPatch

from . import config
from .analysis.styles import rank_of
from .errors import ReportError
from .analysis.metrics import CoverageGrid, MetricInfo, metric_catalogue
from .data.models import Examination, Geometry
from .processing import Processed
from .analysis.technique import checklist, coverage_curve

# the numbers that go on page 1 (everything else stays in the app)
KEY_METRICS = ["exam_time_s", "coverage_total_pct", "mean_force", "peak_force",
               "light_pct", "medium_pct", "deep_pct", "n_presses"]
TECHNIQUE_METRICS = ["coverage_per_min", "t50_s", "t90_s", "path_m", "path_per_pct_mm",
                     "revisit_pct", "press_hop_mm", "quadrant_depth_pct", "right_finger_pct"]
INK, SOFT, ACCENT, PASS, FAIL = "#1f2328", "#5b6470", "#2f6fb5", "#2e7d32", "#c62828"
EVENT_COLOURS = {"lump_reported": "#7b1fa2", "side_switch": "#2f6fb5", "exam_start": "#2e7d32", "exam_end": "#2e7d32"}


def _fmt(value, info: MetricInfo) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "never" if info.key.endswith("_first_s") else "–"
    return f"{value:.{info.decimals}f}{' ' + info.unit if info.unit in ('%', 's') else ''}"


def key_rows(metrics: dict, reference: dict | None, geometry: Geometry,
             cohort: pd.DataFrame | None = None, exam_id: str | None = None, keys: list[str] | None = None) -> list[list[str]]:
    """Table rows. With a cohort: [measure, this exam, group median, rank]; otherwise [measure, this exam, reference]."""
    catalogue = {i.key: i for i in metric_catalogue(geometry)}
    if keys is None:
        keys = list(KEY_METRICS)
        keys[2:2] = [f"coverage_{k}_pct" for k in geometry.breasts]
        keys += [f"lump{l.lump_id}_first_s" for l in geometry.lumps]
    rows = []
    for k in keys:
        info = catalogue[k]
        row = [info.label, _fmt(metrics.get(k), info)]
        if cohort is not None and exam_id is not None and k in cohort.columns:
            r = rank_of(cohort, exam_id, k)
            row += [_fmt(r.get("median"), info), f"{r['rank']} of {r['n']}" if r["rank"] else "–"]
        else:
            row.append(_fmt(reference.get(k), info) if reference else "–")
        rows.append(row)
    return rows


def _table(fig, box, rows, heads, widths, size=7.8):
    ax = fig.add_axes(box)
    ax.axis("off")
    t = ax.table(cellText=rows, colLabels=heads, colWidths=widths, loc="upper left", cellLoc="left")
    t.auto_set_font_size(False); t.set_fontsize(size); t.scale(1, 1.32)
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor("#dde1e6")
        if r == 0:
            cell.set_facecolor("#eef2f7"); cell.set_text_props(weight="bold", color=INK)
        elif r % 2 == 0:
            cell.set_facecolor("#fafbfc")
    return ax


def _header(fig, exam: Examination, page: int, pages: int, title: str):
    fig.add_artist(FancyBboxPatch((0, 0.94), 1, 0.06, boxstyle="square,pad=0", color=ACCENT, transform=fig.transFigure))
    fig.text(0.06, 0.962, "Breast examination review", fontsize=16, weight="bold", color="white")
    fig.text(0.94, 0.962, f"{exam.exam_id}   ·   page {page} of {pages}", fontsize=10, color="white", ha="right")
    fig.text(0.06, 0.912, title, fontsize=13, weight="bold", color=INK)
    fig.text(0.06, 0.02, f"Made with {config.APP_NAME}. Thresholds are provisional until agreed with the study team.",
             fontsize=7, color="#888")


def _wrapped(fig, x, y, lines, width=100, size=9, bullet="•  ", gap=0.017):
    for text in lines:
        for k, line in enumerate(textwrap.wrap(text, width)):
            fig.text(x, y, (bullet if k == 0 else " " * len(bullet) + " ") + line, fontsize=size, color=INK)
            y -= gap
        y -= 0.004
    return y


def _breast_outlines(ax, geometry: Geometry):
    for b in geometry.breasts.values():
        ax.add_patch(Circle((b.centre_z, b.centre_x), b.radius, fill=False, color="#333", lw=0.9))
        ax.plot([b.centre_z - b.radius, b.centre_z + b.radius], [b.centre_x] * 2, ":", color="#555", lw=0.5)
        ax.plot([b.centre_z] * 2, [b.centre_x - b.radius, b.centre_x + b.radius], ":", color="#555", lw=0.5)
        ax.text(b.centre_z, b.centre_x - b.radius - 5, b.label, ha="center", fontsize=8, color=INK)
    for lump in geometry.lumps:
        ax.add_patch(Circle((lump.z, lump.x), lump.radius, fill=False, color=config.LUMP_COLOUR, lw=1.2))


def _map_axes(fig, box, grid: CoverageGrid, title: str):
    ax = fig.add_axes(box)
    extent = [grid.z0, grid.z0 + grid.nz * grid.cell, grid.x0 + grid.nx * grid.cell, grid.x0]
    ax.set_title(title, fontsize=9.5, color=INK)
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    for side in ax.spines.values():
        side.set_color("#dde1e6")
    return ax, extent


def _page_summary(fig, exam, metrics, geometry, tips, reference, cohort, checks):
    passed = sum(c.passed for c in checks)
    fig.add_artist(FancyBboxPatch((0.06, 0.70), 0.27, 0.18, boxstyle="round,pad=0.008", fc="#eef2f7", ec="#dde1e6",
                                  transform=fig.transFigure))
    fig.text(0.195, 0.83, f"{passed} / {len(checks)}", fontsize=30, weight="bold", ha="center", color=ACCENT)
    fig.text(0.195, 0.80, "checklist points met", fontsize=9, ha="center", color=SOFT)
    if cohort is not None:
        fig.text(0.195, 0.745, f"Compared with all {len(cohort)} examinations\nin this study", fontsize=8,
                 ha="center", color=SOFT)

    y = 0.875
    fig.text(0.37, y, "Checklist", fontsize=11, weight="bold", color=INK)
    for c in checks:
        y -= 0.028
        fig.text(0.37, y, "✓" if c.passed else "✗", fontsize=12, weight="bold", color=PASS if c.passed else FAIL)
        fig.text(0.40, y, c.label, fontsize=9, color=INK)
        fig.text(0.40, y - 0.012, c.detail, fontsize=7.5, color=SOFT)

    rows = key_rows(metrics, reference, geometry, cohort, exam.exam_id)
    heads = ["Measure", "This exam", "Group median", "Rank (1 = highest)"] if cohort is not None else ["Measure", "This exam", "Reference"]
    widths = [0.5, 0.16, 0.18, 0.16] if cohort is not None else [0.56, 0.2, 0.24]
    fig.text(0.06, 0.66, "Key measures", fontsize=11, weight="bold", color=INK)
    _table(fig, [0.06, 0.40, 0.88, 0.25], rows, heads, widths)

    fig.text(0.06, 0.38, "Feedback", fontsize=11, weight="bold", color=INK)
    _wrapped(fig, 0.06, 0.355, tips)


def _page_maps(fig, proc, geometry, grid, dwell, first_touch, peak):
    ax, extent = _map_axes(fig, [0.03, 0.50, 0.46, 0.40], grid, "Coverage: green = examined, blue = missed")
    examined = np.where(dwell > 0, np.clip(dwell / 1.5, 0.15, 1), np.nan)
    missed = np.where(grid.any_breast & ~(dwell > 0), 1.0, np.nan)
    ax.imshow(missed, extent=extent, cmap=LinearSegmentedColormap.from_list("m", [config.MISSED_COLOUR] * 2), alpha=0.7)
    ax.imshow(examined, extent=extent, cmap="Greens", vmin=0, vmax=1)
    _breast_outlines(ax, geometry)
    ax.set_ylim(extent[2], extent[3] - 14)

    ax, extent = _map_axes(fig, [0.51, 0.50, 0.46, 0.40], grid, "Hardest press at each spot")
    level = np.full(peak.shape, np.nan)
    level[peak > 0] = 0
    level[peak >= config.LIGHT_MAX_FORCE] = 1
    level[peak >= config.MEDIUM_MAX_FORCE] = 2
    colours = ListedColormap([config.LEVEL_COLOURS[k] for k in ("light", "medium", "deep")])
    ax.imshow(level, extent=extent, cmap=colours, vmin=-0.5, vmax=2.5, alpha=0.9)
    _breast_outlines(ax, geometry)
    ax.set_ylim(extent[2], extent[3] - 14)
    for i, (name, lo, hi) in enumerate((("light", config.CONTACT_FORCE, config.LIGHT_MAX_FORCE),
                                         ("medium", config.LIGHT_MAX_FORCE, config.MEDIUM_MAX_FORCE),
                                         ("deep", config.MEDIUM_MAX_FORCE, None))):
        text = f"{name}: {lo:g}–{hi:g} N" if hi else f"{name}: over {lo:g} N"
        fig.text(0.53 + i * 0.15, 0.49, "■", color=config.LEVEL_COLOURS[name], fontsize=10)
        fig.text(0.548 + i * 0.15, 0.491, text, fontsize=7.5, color=SOFT)

    ax = fig.add_axes([0.09, 0.12, 0.85, 0.30])
    s = proc.samples
    on = s["t"].to_numpy()[s["contact"].to_numpy()]
    start = float(on[0]) if len(on) else 0.0
    times, pct = coverage_curve(first_touch, grid.any_breast, start, proc.duration)
    ax.fill_between(times, pct, color=ACCENT, alpha=0.15, lw=0)
    ax.plot(times, pct, color=ACCENT, lw=1.6)
    for level in (50, 90):
        ax.axhline(level, color="#bbb", lw=0.6, ls="--")
        ax.text(times[0], level + 1.5, f"{level}%", fontsize=7, color=SOFT)
    ax.set_xlim(0, max(proc.duration, 1)); ax.set_ylim(0, 100)
    ax.set_xlabel("Time (s)", fontsize=8); ax.set_ylabel("Area palpated so far (%)", fontsize=8)
    ax.set_title("How quickly the breast area was covered", fontsize=9.5, color=INK)
    ax.tick_params(labelsize=7)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def _page_timeline(fig, exam, proc, metrics, geometry, cohort, events, notes):
    ax = fig.add_axes([0.09, 0.66, 0.85, 0.22])
    s = proc.samples
    for name, lo, hi in (("light", config.CONTACT_FORCE, config.LIGHT_MAX_FORCE),
                         ("medium", config.LIGHT_MAX_FORCE, config.MEDIUM_MAX_FORCE),
                         ("deep", config.MEDIUM_MAX_FORCE, config.FORCE_AXIS_MAX)):
        ax.axhspan(lo, hi, color=config.LEVEL_COLOURS[name], alpha=0.15, lw=0)
        ax.text(1.005, (lo + hi) / 2, name, transform=ax.get_yaxis_transform(), fontsize=7, va="center", color=SOFT)
    for p in proc.phases:
        ax.axvspan(p.t_start, p.t_end, ymin=0.96, ymax=1.0, color="#9aa5b1" if p.breast == "negZ" else "#5b6470", lw=0)
        ax.text((p.t_start + p.t_end) / 2, config.FORCE_AXIS_MAX * 1.03, geometry.breasts[p.breast].label,
                fontsize=6.5, ha="center", color=SOFT)
    ax.plot(s["t"], s["force"], color=INK, lw=0.5)
    for e in events:
        ax.axvline(e["time"], color=EVENT_COLOURS.get(e["kind"], "#999"), lw=1.0, ls="--")
    if events:
        for i, (kind, words) in enumerate((("exam_start", "start / end"), ("side_switch", "switches side"),
                                           ("lump_reported", "lump reported"))):
            fig.text(0.09 + i * 0.17, 0.625, "- -", color=EVENT_COLOURS[kind], fontsize=9, weight="bold")
            fig.text(0.115 + i * 0.17, 0.626, words, fontsize=7.5, color=SOFT)
    ax.set_xlim(0, max(proc.duration, 1)); ax.set_ylim(0, config.FORCE_AXIS_MAX)
    ax.set_xlabel("Time (s)", fontsize=8); ax.set_ylabel(f"Pressure ({config.FORCE_UNIT})", fontsize=8)
    ax.tick_params(labelsize=7)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    fig.text(0.06, 0.575, "Technique", fontsize=11, weight="bold", color=INK)
    rows = key_rows(metrics, None, geometry, cohort, exam.exam_id, TECHNIQUE_METRICS)
    heads = ["Measure", "This exam", "Group median", "Rank (1 = highest)"] if cohort is not None else ["Measure", "This exam", "Reference"]
    widths = [0.5, 0.16, 0.18, 0.16] if cohort is not None else [0.56, 0.2, 0.24]
    _table(fig, [0.06, 0.33, 0.88, 0.235], rows, heads, widths)

    y = 0.30
    fig.text(0.06, y, "What the examiner said", fontsize=11, weight="bold", color=INK)
    y -= 0.025
    if events:
        lines = [f"{int(e['time'] // 60)}:{int(e['time'] % 60):02d}  {e['label']}"
                 + (f" ({e['where']})" if e["where"] else "") for e in events]
        y = _wrapped(fig, 0.06, y, lines[:12], bullet="", size=8.5, gap=0.016)
    else:
        fig.text(0.06, y, "No transcript for this recording.", fontsize=9, color=SOFT)
        y -= 0.02
    if notes.strip():
        y -= 0.015
        fig.text(0.06, y, "Trainer notes", fontsize=11, weight="bold", color=INK)
        _wrapped(fig, 0.06, y - 0.025, textwrap.wrap(notes.strip(), 100)[:6], bullet="")


def write_report(path: Path | str, exam: Examination, proc: Processed, metrics: dict, geometry: Geometry,
                 grid: CoverageGrid, dwell: np.ndarray, tips: list[str],
                 reference: dict | None = None, notes: str = "",
                 cohort: pd.DataFrame | None = None, events: list[dict] | None = None) -> Path:
    path = Path(path)
    events = events or []
    checks = checklist(metrics, geometry)
    first_touch, peak = grid.first_touch(proc.samples), grid.peak_force(proc.samples)
    figs = [plt.figure(figsize=(8.27, 11.69)) for _ in range(3)]          # A4 portrait
    try:
        titles = ["Summary", "Where and how hard", "Timeline and technique"]
        for i, (fig, title) in enumerate(zip(figs, titles)):
            _header(fig, exam, i + 1, len(figs), title)
        _page_summary(figs[0], exam, metrics, geometry, tips, reference, cohort, checks)
        _page_maps(figs[1], proc, geometry, grid, dwell, first_touch, peak)
        _page_timeline(figs[2], exam, proc, metrics, geometry, cohort, events, notes)
        with PdfPages(path) as pdf:
            for fig in figs:
                pdf.savefig(fig)
    except OSError as exc:
        raise ReportError(f"The report could not be saved to '{path.name}'.",
                          "Close the file if it is open in another program, or choose a different folder.") from exc
    finally:
        for fig in figs:
            plt.close(fig)
    return path
