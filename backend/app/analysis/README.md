# Module C: analysis and ML (`backend/app/analysis`)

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

Empty package. Implement on `feature/analysis`.
