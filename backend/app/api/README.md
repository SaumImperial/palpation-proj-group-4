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
| GET | `/sessions/{id}/report` | `SummaryReport` |
| GET | `/health` | `{status, fake_data}` |

## Fake mode

With `FAKE_DATA=1` every endpoint serves deterministic random data for 14
sessions (`fake.py`). Without it the endpoints return HTTP 501 until the real
pipeline is wired in.
