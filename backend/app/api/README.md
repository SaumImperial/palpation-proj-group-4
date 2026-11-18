# API (`backend/app/api`)

**Inputs:** calls into modules A, B and C.

**Outputs:** JSON over HTTP. `schemas.py` holds the Pydantic response models
and is the contract with the frontend (module D): change a schema here and
the frontend must change with it in the same PR.

**Forward-only rule:** the API orchestrates the pipeline (A -> B -> C) and
serialises results. It never parses files itself and never does analysis.

## Endpoints

| method | path | response schema |
|---|---|---|
| GET | `/sessions` | `SessionList` |
| GET | `/sessions/{id}` | `SessionDetail` |
| POST | `/sessions` (multipart: `file` + metadata fields) | `SessionCreateResponse` |
| GET | `/sessions/{id}/heatmap` | `HeatmapResponse` |
| GET | `/sessions/{id}/pressure` | `PressureSeriesResponse` |
| GET | `/sessions/{id}/path?finger=left\|right` | `FingerPathResponse` |
| GET | `/sessions/{id}/report` | `SummaryReport` |
| GET | `/sessions/{id}/sites?finger=left\|right\|both` | `SitesResponse` (palpation sites in time order: the search pattern) |
| GET | `/sessions/{id}/pad_frames?max_frames=600` | `PadFramesResponse` (downsampled pad frames, base64 bytes) |
| GET | `/model/mesh` | `MeshResponse` (breast model surface, tracker frame) |
| GET | `/analysis/features` | `FeaturesResponse` (per-session feature table, module C) |
| GET | `/analysis/groups?by=role\|experience_level\|has_pressure_pad` | `GroupsResponse` (mean ± sd per group) |
| GET | `/config/pressure_bands` | `PressureBandsResponse` (light/medium/deep force edges) |
| GET | `/health` | `{status, fake_data}` |

## Modes

With `FAKE_DATA=1` every endpoint serves deterministic random data for 14
sessions (`fake.py`). Without it, `store.py` lists `data/metadata.csv` and
loads ingested sessions from `data/processed/` (small in-memory cache);
`POST /sessions` stores the upload in `data/raw/`, appends a metadata row and
ingests it. Real-mode status codes: 404 unknown session or no pad data,
409 listed but not ingested, 503 no metadata file. `/report` is computed by
the provisional module C baseline (`app/analysis/baseline.py`) and lists in
`notes` how estimated fields were obtained.
