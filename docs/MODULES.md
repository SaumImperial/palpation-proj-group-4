# Backend modules: what each one takes in and gives out

Data only flows forward: **A → B → C → routes → page**. A module never reaches back into an
earlier one's raw material (for example, module C never reads CSV files).

## A. Data layer: `api/data/`

| | |
|---|---|
| **Takes in** | a data folder: the version folders of recording CSVs, plus the optional `participants.csv`, `exams.csv`, `geometry.json`, `events.csv`, `videos.csv` |
| **Gives out** | a `Dataset` (`models.py`): one `Examination` per recording with its samples as a table (`t`, `x1 y1 z1 f1`, `x2 y2 z2 f2`, orientations), its participant, plus the `Geometry` (breasts, lumps, pad layout, and which of those are still estimates) and any files that were skipped (`problems`) or repaired (`notes`) |
| **Main functions** | `io.load_dataset(folder, version)`, `io.load_recording(path)`, `io.load_events`, `io.load_videos` |
| **Good to know** | the only place that knows the CSV column layout. Filtered copies saved with rounded numbers get their exact times back from the raw file. `TODO` in the optional files means "not known yet" |
| **Tests** | `tests/test_data.py` |

## B. Signal processing: `api/processing.py`

| | |
|---|---|
| **Takes in** | one `Examination` and the `Geometry` (and whether to trim) |
| **Gives out** | `Processed`: the cleaned samples (force zeroed, tracker glitches and force spikes removed, clock starting at 0, contact flags, the harder-pressing finger, which breast), the `presses` (start, end, peak, position, finger) and the `phases` (time spent on each breast). `process_pad` does the same for the pressure pad |
| **Main functions** | `process(exam, geometry, trim)`, `process_pad(pad, samples)` |
| **Tests** | `tests/test_analysis.py` (presses, trim) |

## C. Analysis: `api/analysis/` and `api/ml/`

| | |
|---|---|
| **Takes in** | module B's `Processed` and the `Geometry` |
| **Gives out** | a dict of measures per examination (`metrics.compute_metrics`; names, units and groups in `metric_catalogue`), the coverage grid and maps, feedback tips, the 6-point checklist (`technique.checklist`), the table of every examination (`feature_table`), group averages, ranks and technique styles (`styles.styles`, PCA + k-means), the search path measures and ideal route (`pathing`). `api/ml/`: the route model for new patients (`route_model`, random forest, saved in `data/model/`), stroke types (`strokes`, k-means on short pieces of movement), the expert vs novice classifier (`skill`, waits for experience levels) and the checks against the transcripts (`transcript_check`) |
| **Good to know** | every threshold is in `api/config.py`; the guessed ones are listed in `ESTIMATES` |
| **Tests** | `tests/test_analysis.py` (measures in range, checklist), `tests/test_pathing.py`, `tests/test_ml.py` |

## Serving it: `api/store.py`, `api/payloads.py`, `api/routes/`

`store.py` keeps what is loaded and caches each examination's results; `payloads.py` turns them
into JSON; `routes/` are the endpoints, all under `/api/py` (list in `docs/FEATURES.md`). The
browser's side of that contract is `app/lib/api.ts`: change both together. Tests:
`tests/test_api.py`, which runs the real app on a local port.

`report_pdf.py` (PDF reports) and `model_fit.py` (where the 3D model sat in each recording) sit
beside module C and only use its outputs.
