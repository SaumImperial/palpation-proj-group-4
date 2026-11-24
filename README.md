# Palpation data tool

Web tool that loads, processes, analyses and visualises palpation data from
the SiMMS sensorised breast model used in clinical breast examination training.
Imperial BIOE70071 Software Engineering, Group 4, supervised by Prof Fernando
Bello (SiMMS lab).

## Architecture

Four modules in a forward-only pipeline:

```
A. data  ->  B. processing  ->  C. analysis  ->  D. visualisation
   (backend/app/data)   (backend/app/processing)   (backend/app/analysis)   (frontend/)
```

| module | turns | into |
|---|---|---|
| A data layer | raw files | validated, typed `Session` objects |
| B signal processing | a `Session` | strokes, contact mask, surface pressure map |
| C analysis and ML | B's output | feature vector per session, group statistics, model results |
| D visualisation | the API's JSON | the web app |

**Data only flows forward.** D never parses files, C never touches raw sensor
arrays, B never reads metadata. Each module's `README.md` states its inputs
and outputs. `backend/app/api/schemas.py` is the JSON contract between the
backend and the frontend.

## Repo layout

```
backend/app/{main.py, config.py, data/, processing/, analysis/, api/}
backend/tests/              pytest
backend/pyproject.toml
frontend/src/{components/, api.js, App.jsx}
frontend/package.json       React + Vite, Plotly.js (2D charts), three.js via react-three-fiber (3D viewer), Vitest
data/{raw/, processed/, sample/, metadata.csv}
scripts/make_sample_data.py
.github/workflows/ci.yml    pytest + vitest on every PR to main
```

## Setup

Requires **Python 3.11** (not 3.12+ yet: pinned in `pyproject.toml`), **Node 20+** and git.
Tip: if you can, clone outside synced folders (OneDrive, iCloud); `.venv/` and
`node_modules/` contain tens of thousands of files and sync slowly.

### macOS

```bash
brew install python@3.11 node
git clone https://github.com/SaumImperial/palpation-proj-group-4.git
cd palpation-proj-group-4/backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cd ../frontend
npm install
```

### Windows (PowerShell)

Install Python 3.11 from python.org (tick "Add to PATH") and Node LTS from nodejs.org, then:

```powershell
git clone https://github.com/SaumImperial/palpation-proj-group-4.git
cd palpation-proj-group-4\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cd ..\frontend
npm install
```

If activation is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## Running

Two terminals, backend first.

**Backend** (from `backend/`, venv active). Fake mode serves 14 synthetic
sessions so the frontend can be built before the real pipeline exists:

```bash
# macOS / Linux
FAKE_DATA=1 uvicorn app.main:app --reload --port 8000
```

```powershell
# Windows PowerShell
$env:FAKE_DATA = "1"; uvicorn app.main:app --reload --port 8000
```

Interactive API docs: http://localhost:8000/docs.

**Real data.** Without `FAKE_DATA=1` the backend serves the recordings in
`data/raw/`. One-time setup after copying the raw CSVs there (see Data below):

```bash
python scripts/make_metadata.py     # writes data/metadata.csv (fill in roles and levels by hand)
```

```bash
python scripts/ingest_all.py        # parses, validates and caches every session into data/processed/
```

```bash
python scripts/make_mesh.py "../Data/3D Breast Model/full_breast model.obj"   # optional: breast model for the 3D view
```

```bash
python scripts/fit_session_offsets.py   # optional: per-session model shift (the model moved a little between recordings)
```

```bash
uvicorn app.main:app --reload --port 8000
```

The summary report is computed by a provisional module C baseline; its
`notes` say how each estimated figure was obtained.

**Frontend** (from `frontend/`):

```bash
npm run dev
```

Open http://localhost:5173 (dark theme by default; the sun / moon button at the bottom of the left rail switches to light). The frontend calls `http://localhost:8000` by
default; override with `VITE_API_URL` in `frontend/.env.local`
(see `.env.example`).

## Login

Participant data must not be open to anyone who finds the port. The committed
`data/users.json` holds a development account for each group member (`carla`,
`saad`, `khizar`, `saum`); the shared password is in the group chat. Add or
change an account with:

```bash
cd backend && source .venv/bin/activate && cd .. && python scripts/add_user.py <your-name>
```

Every API route except `/health` and `/auth/*` needs the session cookie the
sign-in screen sets (12 hours). Set `PALPATION_SECRET` in the backend's
environment so sign-ins survive a restart; `PALPATION_AUTH=0` switches the
check off for local development. Passwords are stored as salted PBKDF2 hashes,
never in plain text. Replace the shared development password before the tool
runs anywhere other than a group member's own machine.

## Videos

Put session videos under `data/videos/` (gitignored) and map them in
`data/metadata.csv` with `video_file` and `video_offset_s`. The player then
shows the video in the scorecard, following the playback clock; the offset
(seconds added to session time to get video time) is adjustable in the app.
`python scripts/list_videos.py "../Data/Videos"` lists candidate files, and
`--copy ID014=IMG_9627.MOV` copies and maps one.

## Tests

```bash
cd backend && FAKE_DATA=1 pytest        # Windows: $env:FAKE_DATA="1"; pytest
cd frontend && npm test
```

CI runs both on every pull request to `main`.

## Data

The recordings (`Data.zip` from the lab) stay **out of git** until the
supervisor confirms they may leave Imperial systems. Unzip locally and copy
the 14 raw CSVs from `Data/Sensors/Backup/raw data/` into `data/raw/`
(ignored), then run the two scripts above. `data/metadata.csv` and
`data/processed/` are ignored too. `data/sample/` holds tiny synthetic files
in the same format for tests and demos; regenerate them with
`python scripts/make_sample_data.py`. The raw format is documented in
`backend/app/data/README.md`.

## Contributing

See `CONTRIBUTING.md`: one branch per module, small PRs into `main`, every PR
reviewed by someone other than its author, conventional commit messages.
