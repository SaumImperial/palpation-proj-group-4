# Palpation Review (v2)

Desktop app for trainers and trainee clinicians to review clinical breast
examinations recorded on a sensorised silicone model: replay, coverage maps,
pressure, lump timings, feedback tips, side-by-side comparison and a PDF report.

No machine learning in this version. `palpation/ml_placeholder.py` marks where it goes later.

## Run it

- **Mac:** double-click `run.command` (first time: right-click, Open).
- **Windows:** double-click `run.bat`.

The first run creates a private Python environment in `.venv` and installs the
libraries in `requirements.txt`. The app opens with the real study data in `data/real` (raw version).

By hand: Python 3.11, then

    python3.11 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt     (Windows: .venv\Scripts\python)
    .venv/bin/python main.py                                 (or: main.py path/to/folder_or_file.csv)

Versions used: Python 3.11, PySide6 6.8, pyqtgraph 0.14, numpy 2.4, pandas 3.1, matplotlib 3.11, PyOpenGL 3.1.

## Test it

    .venv/bin/python -m pytest -q

Tests use tiny hand-made recordings with known answers, plus one set that starts
the real app without a screen and clicks through every tab.

## The tabs

| Tab | What it is for |
|---|---|
| Review | One examination: last-X-seconds map, coverage map, pressure plot, playback, jump-to-event, senior reference path, trainer notes. Tick "Pressure pad" to see what the pad under the model feels at that moment |
| Compare two | Two examinations side by side, linked playback (by seconds or by % of the examination), table of differences |
| Summary and report | Every measure beside the senior average, feedback tips, three-page PDF export (with group ranks and transcript events) |
| All examinations | Sortable table of every measure, group averages, pick two rows to compare, save as CSV |
| 3D view | The model surface with the finger path and current finger positions |

## How the code is organised

    main.py                 starts the app
    palpation/
      config.py             EVERY threshold, unit, colour and geometry default
      io.py                 reading files; the ONLY place that knows raw column names
      model.py              dataclasses: Examination, Participant, Lump, Breast, Geometry, Surface, Dataset
      errors.py             our exceptions (message + what to do)
      processing.py         glitch removal, contact, trimming, presses, per-breast phases
      metrics.py            coverage grid, all measures, feedback tips, feature table, group averages
      technique.py          search efficiency, revisits, pressure per quadrant, checklist
      analysis.py           group ranks, technique styles (clustering), transcript events on the exam clock
      report.py             three-page PDF
      ml_placeholder.py     empty on purpose
      ui/
        main_window.py      toolbar and tabs
        session.py          what is loaded, with cached results (shared by all views)
        review_view.py, compare_view.py, summary_view.py, table_view.py, model3d_view.py
        widgets/            map_view, pressure_plot, playback, exam_pane, metric_table
        colours.py, dialogs.py, theme.py
    data/real/              the study data (not in git): Backup/<version>/IDxxx.csv, plus the model surface
    data/real/_checks/      the scripts and plots behind REAL_DATA_REPORT.md
    tests/

Rules: logic modules never import from `ui/`. Only `io.py` reads raw columns.
All numbers that might change live in `config.py`.

## The study data

1. The raw recordings are already in `data/real/Backup/raw data/`. For the other two versions, copy
   `high force filtered` and `Moving average filter` from `Sensors/Backup` in the Teams "General" folder
   into `data/real/Backup/`. They are too big for git. Do not copy the videos.
2. Click **Open study data**, then pick a **Version**:
   - **Raw data** (default): as recorded. The app removes each sensor's resting offset and drops force spikes above 5 N.
   - **High force filtered**: the customer's cleaned copy. Only ID013 to ID019 load; the older files were saved with too few digits.
   - **Moving average**: the customer's smoothed copy. Every subject has pressure-pad data here.
3. Column positions: `COLUMN_POSITIONS` at the top of `palpation/io.py`.
4. Thresholds, units, breast positions, pad layout: `palpation/config.py` (lines marked GUESS were estimated from the data).
5. Not in the data yet: lump positions, experience levels, patient/teaching mode. Add a `geometry.json`
   (lumps) and a `participants.csv` (experience_level) to `data/real/` when the customer sends them.

See `REAL_DATA_REPORT.md` for what is in every file.

Errors never show a stack trace to the user; unexpected ones are written to `error.log`.
