# Group 4 - Breast Palpation Project

A web app for reviewing clinical breast examination recordings. Each recording is a CSV of fingertip positions and forces sampled 10 times a second.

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
| `participants.csv` | experience level and job title per participant |
| `exams.csv` | which recording is patient mode or teaching mode |
| `geometry.json` | breast centres and lump positions, in mm |
| `surface_heightmap.npz` | height map of the model for the 3D view |

Only `recordings/` is required. The data in the repo is synthetic. There are 14 participants with two examinations each.

Axes: X runs head to feet, Y is height above the table, Z runs across the chest. Hand 1 is the left index finger and hand 2 is the right.

## API

| Route | Returns |
|---|---|
| `GET /api/py/dataset` | list of examinations, breast and lump positions |
| `GET /api/py/exams/{id}` | cleaned samples for both fingers, phases and presses |
| `GET /api/py/exams/{id}?trim=true` | the same with the waiting time at both ends cut off |
| `GET /api/py/surface` | height map for the 3D model |
| `GET /api/py/settings` | force thresholds and labels |

Errors come back as `{"message": "...", "hint": "..."}`.

## Backend layout

| File | Job |
|---|---|
| `api/config.py` | every threshold, unit and file name |
| `api/loader.py` | reads the files, holds the column name mapping |
| `api/processing.py` | removes glitches, finds contact, splits presses and phases |
| `api/payloads.py` | builds the JSON sent to the front end |
| `api/index.py` | the routes |
| `api/analysis.py`, `api/ml.py` | not started yet |

The force thresholds in `config.py` are guesses from the synthetic data and need checking against the real recordings.

## Tests

```bash
python -m pytest tests
```
