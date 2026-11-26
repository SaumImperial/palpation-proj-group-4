# Module A: data layer (`api/data`)

**Inputs:** raw recordings in `data/raw/`, `data/metadata.csv` (labels),
`data/lumps.csv` (lump positions), `data/layout_v1.csv` (sensor positions).

**Outputs:** validated, typed `Session` objects (plus `Participant`, `Lump`,
`SensorLayout`) and a parquet cache in `data/processed/`.

**Forward-only rule:** this module is the only one allowed to open files under
`data/`. It never imports from `processing`, `analysis` or `api`. Everything
downstream gets its data through `Session` getters.

## Raw file format (confirmed on the SiMMS recordings, Nov 2026)

Headerless CSV, one row per frame, about **12 Hz** (median frame gap 84 ms).
14 raw recordings of 90 to 315 s (1 100 to 3 700 frames), plus ID013, which
exists only as the lab's `high force filtered` export (rows around force
glitches removed, so it has gaps of up to 2 s and starts at t = 52 s; ingest it
with `scripts/ingest_all.py --max-gap-s 3`). Columns:

| index | content | unit |
|---|---|---|
| 0 | time since start | s |
| 1..3 | left index position (x, y, z) | mm, trakSTAR frame |
| 4..7 | left index orientation (quaternion) | – |
| 8 | left index force (FingerTPS) | N |
| 9..11 | right index position | mm |
| 12..15 | right index orientation | – |
| 16 | right index force | N |
| 17..2304 | pressure pad, 44 rows x 52 cols, row-major (`sensor_id = row*52 + col`) | pad ADC units |

Early recordings (ID002 to ID011) either have only the 17 tracker columns or
leave the 2288 pad columns empty; later ones (ID014 onward) fill them.
`y` points up and the navel is at (174.5, 56.4, -16.4) mm. Two filtered
variants also exist (`high force filtered`: impulses above 5 N removed;
`Moving average filter`: window 3) but module A reads the raw files only.

Known quirks of the raw files:

- Six recordings (ID002, ID014 to ID019) carry no date anywhere; `Session.date`
  is `None` for them until the lab supplies one via `metadata.csv`.
- The force channels contain impulsive glitches (up to ~150 N, one of ~10 kN
  in ID016). `validate()` accepts them; module B filters them (the lab's own
  "high force filtered" export uses a 5 N threshold).
- Pad readings are small floats in `[0, 0.007]` with unknown units.
- Tracker positions occasionally jump beyond ±300 mm (a known spike at y = 300 mm);
  1,688 finger-frames across the 14 recordings, nearly all while hovering. Module B
  masks them (`POSITION_LIMIT_MM`), the same cut the previous analysis used.
- The tracker sits on the fingernail, so positions are the back of the fingertip,
  roughly 10–15 mm from the pad. A fit of a fixed sensor-frame offset against the
  model surface finds nothing recoverable (under 2 mm, no residual gain), so no
  offset is applied; the 12 mm palpated radius absorbs it.
- Participant role and experience level are not in the data; `metadata.csv`
  holds `unknown` until the lab tells us.

## Breast model

`Data/3D Breast Model/full_breast model.obj` (Blender export, mm) was captured
with the same trakSTAR system. Its frame differs from the recordings by an axis
swap and an offset, fitted on 18 Nov 2026 by matching finger contact points to
the surface (`scripts/make_mesh.py` has the numbers and the residuals). Treat
it as an estimate until the lab confirms the transform. `scripts/fit_session_offsets.py`
refits a per-session translation (the model moved by up to ~18 mm between
recordings). Pressing fingers sit up to ~60 mm below the mesh breast peaks:
the soft breasts flatten against the chest wall during palpation, so this is
not an alignment error.
`make_mesh.py` also tags each vertex as top surface and, within it, as breast
mound (rises more than 12 mm above the local baseline): a geometric stand-in
for the breast region until nipple positions are known. The viewer's
"palpated %" divides by that region.

## Status

`models.py` and `io.py` are implemented and tested against `data/sample/`.
Workflow: `scripts/make_metadata.py` writes the metadata template from
`data/raw/`, `scripts/ingest_all.py` parses, validates and caches every
session, and the API reads the cache via `api/store.py`.
