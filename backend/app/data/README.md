# Module A: data layer (`backend/app/data`)

**Inputs:** raw recordings in `data/raw/`, `data/metadata.csv` (labels),
`data/lumps.csv` (lump positions), `data/layout_v1.csv` (sensor positions).

**Outputs:** validated, typed `Session` objects (plus `Participant`, `Lump`,
`SensorLayout`) and a parquet cache in `data/processed/`.

**Forward-only rule:** this module is the only one allowed to open files under
`data/`. It never imports from `processing`, `analysis` or `api`. Everything
downstream gets its data through `Session` getters.

## Raw file format (confirmed on the SiMMS recordings, Nov 2026)

Headerless CSV, one row per frame, about **12 Hz** (median frame gap 84 ms).
14 recordings of 90 to 315 s (1 100 to 3 700 frames). Columns:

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

## Status

`models.py` is complete. Every function in `io.py` raises `NotImplementedError`
until implemented on `feature/data`.
