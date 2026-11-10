# Group 4 - Breast Palpation Project

A web app for reviewing clinical breast examination recordings. Each recording is a CSV of fingertip positions and forces sampled 10 times a second, plus the frames from a pressure pad under the silicone model.

- Front end: Next.js, React and TypeScript in `app/`
- Back end: FastAPI in `api/`

## Running it

You need Node and Python 3.11.

```bash
python3 -m venv venv
source venv/bin/activate
npm install
npm run dev
```

The site is at http://localhost:3000 and the API at http://127.0.0.1:8000. Interactive API docs are at http://localhost:3000/docs.

## Data

The backend reads from `api/data/`. Set the `PALPATION_DATA` environment variable to use another folder.

| File | What it holds |
|---|---|
| `recordings/*.csv` | one file per examination, named `participant_exam.csv` |
| `pressure_pad/*_pad.npz` | pressure pad frames for one examination: `time` and `frames[n, 44, 52]`, one byte per sensor |
| `participants.csv` | experience level and job title per participant |
| `exams.csv` | which recording is patient mode or teaching mode |
| `geometry.json` | breast centres, lump positions and the pad layout, in mm |
| `surface_heightmap.npz` | height map of the model for the 3D view |

Only `recordings/` is required. An examination without a pad file still loads. The data in the repo is synthetic. There are 14 participants with two examinations each.

Axes: X runs head to feet, Y is height above the table, Z runs across the chest. Hand 1 is the left index finger and hand 2 is the right.

Pad frames are indexed `[row][col]`. Rows run along X and columns along Z. `dataset.pad` gives the grid size, cell size and the position of the first row and column, so a sensor index can be turned into a position on the model.

## API

| Route | Returns |
|---|---|
| `GET /api/py/dataset` | list of examinations, breast and lump positions |
| `GET /api/py/exams/{id}` | cleaned samples for both fingers, phases and presses |
| `GET /api/py/exams/{id}?trim=true` | the same with the waiting time at both ends cut off |
| `GET /api/py/exams/{id}/pad` | pad maps for the whole exam: accumulated pressure, time in contact, peak, plus total pressure per sample |
| `GET /api/py/exams/{id}/pad/frames` | pad frames for playback as raw bytes, one byte per sensor, one frame per sample |
| `GET /api/py/surface` | height map for the 3D model |
| `GET /api/py/settings` | force thresholds and labels |

Errors come back as `{"message": "...", "hint": "..."}`.

## Backend layout

| File | Job |
|---|---|
| `api/config.py` | every threshold, unit and file name |
| `api/loader.py` | reads the files, holds the column name mapping |
| `api/model.py` | data classes, including `SensorLayout` for the pad grid |
| `api/processing.py` | removes glitches, finds contact, splits presses and phases, removes the pad baseline and builds the pad maps |
| `api/payloads.py` | builds the JSON sent to the front end |
| `api/index.py` | the routes |
| `api/analysis.py`, `api/ml.py` | not started yet |

The force thresholds, pad layout and pad thresholds in `config.py` are guesses from the synthetic data and need checking against the real recordings. The pad file format is also a guess.

## Tests

```bash
python -m pytest tests
```
