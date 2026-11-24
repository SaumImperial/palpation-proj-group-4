# Module C: analysis and ML (`api/analysis.py`, `api/ml.py`)

**Inputs:** module B outputs (strokes, contact mask, pressure map) plus the
scalar session fields (`participant`, `sample_rate_hz`, `duration_s`) and
the `Lump` list.

**Outputs:**
- feature vector per session (`% area palpated`, mean/peak pressure, time per
  pressure band, duration, time per quadrant, time near each lump, time to
  first lump contact), attached with `Session.set_features()`
- group statistics across sessions (by role / experience level)
- model results (scikit-learn), e.g. novice vs expert classification

**Forward-only rule:** never touches raw sensor arrays (`Session.readings`)
and never reads files. Consumes B's outputs only.

## Status

`analysis.py` is a provisional implementation of the per-session report
(`session_report()`): time per pressure band (stronger finger per frame),
mean/peak force over contact, % area palpated (breast-mound vertices of the
model within 12 mm of a press, or a disc-over-hull estimate without the
model), time per quadrant (split at each mound's centroid as a nipple proxy)
and lump contacts (empty until `data/lumps.csv` exists). Every estimate is
listed in the report's `notes`. `session_features()` flattens a report + sites summary + metadata into one
row (`FEATURE_NAMES`) and `group_stats()` gives mean ± sd per group
(`role`, `experience_level`, `has_pressure_pad`); served by
`GET /analysis/features` and `GET /analysis/groups` (cached per data state in
`api/store.py`). Models (e.g. novice vs expert) are not started.
The owner of `feature/analysis` is expected to replace this; keep
`session_report()`'s signature or update `api/routes.py`.
