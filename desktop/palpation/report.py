"""One-page PDF report for an examination. Drawn with matplotlib; no UI imports."""

from __future__ import annotations

import math
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Circle

from . import config
from .errors import ReportError
from .metrics import CoverageGrid, MetricInfo, metric_catalogue
from .model import Examination, Geometry
from .processing import Processed

# the numbers that go on the page (everything else stays in the app)
KEY_METRICS = ["exam_time_s", "coverage_total_pct", "mean_force", "peak_force",
               "light_pct", "medium_pct", "deep_pct", "n_presses"]


def _fmt(value, info: MetricInfo) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "never" if info.key.endswith("_first_s") else "–"
    return f"{value:.{info.decimals}f}{' ' + info.unit if info.unit in ('%', 's') else ''}"


def key_rows(metrics: dict, reference: dict | None, geometry: Geometry) -> list[list[str]]:
    """Table rows [measure, this examination, senior average] for the report."""
    catalogue = {i.key: i for i in metric_catalogue(geometry)}
    keys = list(KEY_METRICS)
    keys[2:2] = [f"coverage_{k}_pct" for k in geometry.breasts]
    keys += [f"lump{l.lump_id}_first_s" for l in geometry.lumps]
    return [[catalogue[k].label, _fmt(metrics.get(k), catalogue[k]),
             _fmt(reference.get(k), catalogue[k]) if reference else "–"] for k in keys]


def write_report(path: Path | str, exam: Examination, proc: Processed, metrics: dict, geometry: Geometry,
                 grid: CoverageGrid, dwell: np.ndarray, tips: list[str],
                 reference: dict | None = None, notes: str = "") -> Path:
    path = Path(path)
    fig = plt.figure(figsize=(8.27, 11.69))            # A4 portrait
    try:
        fig.text(0.07, 0.955, "Breast examination review", fontsize=18, weight="bold")
        who = exam.participant
        fig.text(0.07, 0.93, f"{exam.exam_id}   |   {who.experience_level} clinician   |   {exam.mode} mode"
                 + (f"   |   {who.job_title}" if who.job_title else ""), fontsize=10, color="#444")

        ax = fig.add_axes([0.07, 0.60, 0.42, 0.30])
        ax.axis("off")
        table = ax.table(cellText=key_rows(metrics, reference, geometry),
                         colLabels=["Measure", "This exam", "Senior average"],
                         colWidths=[0.56, 0.2, 0.24], loc="upper left", cellLoc="left")
        table.auto_set_font_size(False); table.set_fontsize(7.5); table.scale(1, 1.25)
        for (r, _), cell in table.get_celld().items():
            cell.set_edgecolor("#cccccc")
            if r == 0:
                cell.set_facecolor("#e8edf3"); cell.set_text_props(weight="bold")

        ax = fig.add_axes([0.53, 0.60, 0.42, 0.30])
        examined = np.where(dwell > 0, np.clip(dwell / 1.5, 0.15, 1), np.nan)
        missed = np.where(grid.any_breast & ~(dwell > 0), 1.0, np.nan)
        extent = [grid.z0, grid.z0 + grid.nz * grid.cell, grid.x0 + grid.nx * grid.cell, grid.x0]
        ax.imshow(missed, extent=extent, cmap=LinearSegmentedColormap.from_list("m", [config.MISSED_COLOUR] * 2), alpha=0.75)
        ax.imshow(examined, extent=extent, cmap="Greens", vmin=0, vmax=1)
        for b in geometry.breasts.values():
            ax.add_patch(Circle((b.centre_z, b.centre_x), b.radius, fill=False, color="#333", lw=1))
            ax.plot([b.centre_z - b.radius, b.centre_z + b.radius], [b.centre_x] * 2, ":", color="#333", lw=0.6)
            ax.plot([b.centre_z] * 2, [b.centre_x - b.radius, b.centre_x + b.radius], ":", color="#333", lw=0.6)
            ax.text(b.centre_z, b.centre_x - b.radius - 4, b.label, ha="center", fontsize=8)
        for lump in geometry.lumps:
            ax.add_patch(Circle((lump.z, lump.x), lump.radius, fill=False, color=config.LUMP_COLOUR, lw=1.2))
        ax.set_title("Coverage: green = examined, blue = missed, rings = lumps", fontsize=9)
        ax.set_ylim(extent[2], extent[3] - 14)
        ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])

        ax = fig.add_axes([0.09, 0.40, 0.86, 0.15])
        s = proc.samples
        for name, lo, hi in (("light", config.CONTACT_FORCE, config.LIGHT_MAX_FORCE),
                             ("medium", config.LIGHT_MAX_FORCE, config.MEDIUM_MAX_FORCE),
                             ("deep", config.MEDIUM_MAX_FORCE, config.FORCE_AXIS_MAX)):
            ax.axhspan(lo, hi, color=config.LEVEL_COLOURS[name], alpha=0.18, lw=0)
            ax.text(0.003, (lo + hi) / 2, name, transform=ax.get_yaxis_transform(), fontsize=7, va="center")
        ax.plot(s["t"], s["force"], color="#222", lw=0.6)
        ax.set_xlim(0, max(proc.duration, 1)); ax.set_ylim(0, config.FORCE_AXIS_MAX)
        ax.set_xlabel("Time (s)", fontsize=8); ax.set_ylabel(f"Pressure ({config.FORCE_UNIT})", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.set_title("Pressure during the examination", fontsize=9)

        y = 0.34
        fig.text(0.07, y, "Feedback", fontsize=12, weight="bold")
        for tip in tips:
            lines = textwrap.wrap(tip, 105)
            y -= 0.006
            for k, line in enumerate(lines):
                y -= 0.016
                fig.text(0.07, y, ("•  " if k == 0 else "    ") + line, fontsize=9)
        if notes.strip():
            y -= 0.035
            fig.text(0.07, y, "Trainer notes", fontsize=12, weight="bold")
            for line in textwrap.wrap(notes.strip(), 105)[:10]:
                y -= 0.016
                fig.text(0.07, y, line, fontsize=9)
        fig.text(0.07, 0.03, f"Made with {config.APP_NAME}. Thresholds and geometry are provisional until checked "
                 "against real study data.", fontsize=7, color="#777")

        with PdfPages(path) as pdf:
            pdf.savefig(fig)
    except OSError as exc:
        raise ReportError(f"The report could not be saved to '{path.name}'.",
                          "Close the file if it is open in another program, or choose a different folder.") from exc
    finally:
        plt.close(fig)
    return path
