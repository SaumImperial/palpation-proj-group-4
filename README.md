# Palpation data tool

Web tool that loads, processes, analyses and visualises palpation data from
the SiMMS sensorised breast model used in clinical breast examination training.
Imperial BIOE70071 Software Engineering, Group 4, supervised by Prof Fernando
Bello (SiMMS lab).

## Architecture

Four modules in a forward-only pipeline:

```
A. data  ->  B. processing  ->  C. analysis  ->  D. visualisation
      (api/data/)        (api/processing.py)       (api/analysis.py, patterns.py, ml.py)   (app/)
```

| module | turns | into |
|---|---|---|
| A data layer | raw files | validated, typed `Session` objects |
| B signal processing | a `Session` | strokes, contact mask, surface pressure map |
| C analysis and ML | B's output | feature vector per session, group statistics, search-pattern analysis (regions, directions, episodes), motion motifs and session similarity (see `docs/analysis.md`, `docs/references.md`) |
| D visualisation | the API's JSON | the web app |

**Data only flows forward.** D never parses files, C never touches raw sensor
arrays, B never reads metadata. Each module's `README.md` states its inputs
and outputs (`api/data/README.md`, `docs/`). `api/schemas.py` is the JSON
contract between the backend and the frontend.

## Repo layout

The tree follows the Next.js + FastAPI starter that `main` was created from:
Python under `api/`, the web app under `app/`, one `npm run dev` for both.

```
api/index.py                FastAPI app; every route is served under /api/py
api/{data/, processing.py, analysis.py, patterns.py, ml.py}   modules A, B, C
api/{routes.py, schemas.py, auth.py, store.py, fake.py, config.py}
app/{layout.tsx, page.tsx, globals.css}          Next.js 14 entry (the page loads the React app client-side)
app/components/             React components (App.jsx, Viewer3D.jsx, ...)
app/lib/                    api.js client, theme, playback helpers + their Vitest tests
tests/                      pytest
docs/                       module notes (processing, analysis, api) and references
data/{raw/, processed/, sample/, metadata.csv, users.json}
scripts/                    ingest, metadata, mesh, sample data, add_user
next.config.js              proxies /api/py/* to uvicorn on port 8000 in development
requirements.txt, requirements-dev.txt, package.json
.github/workflows/ci.yml    pytest + vitest + next build on every PR to main
```

## Setup

Requires **Python 3.11**, **Node 20+** and git.
Tip: if you can, clone outside synced folders (OneDrive, iCloud); `venv/` and
`node_modules/` contain tens of thousands of files and sync slowly.

### macOS

```bash
brew install python@3.11 node
git clone https://github.com/SaumImperial/palpation-proj-group-4.git
cd palpation-proj-group-4
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
npm install
```

### Windows (PowerShell)

Install Python 3.11 from python.org (tick "Add to PATH") and Node LTS from nodejs.org, then:

```powershell
git clone https://github.com/SaumImperial/palpation-proj-group-4.git
cd palpation-proj-group-4
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install
```

If activation is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## Running

One terminal, venv active, from the repo root. `npm run dev` starts the
Next.js dev server (port 3000) and uvicorn (port 8000) together; the page
calls `/api/py/*` on its own origin and Next.js proxies that to uvicorn.
Fake mode serves 14 synthetic sessions so the frontend works before the real
pipeline exists:

```bash
# macOS / Linux
FAKE_DATA=1 npm run dev
```

```powershell
# Windows PowerShell
$env:FAKE_DATA = "1"; npm run dev
```

Open http://localhost:3000 (dark theme by default; the sun / moon button at
the bottom of the left rail switches to light). Interactive API docs:
http://localhost:3000/docs.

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
npm run dev
```

The summary report is computed by a provisional module C baseline; its
`notes` say how each estimated figure was obtained. The **Paths** tab of a
session and of the Compare page shows the search-pattern analysis and the
motion-motif / similarity results (`docs/analysis.md` explains the methods,
`docs/references.md` lists the sources). The motif autoencoder needs PyTorch:

```bash
pip install -r requirements-ml.txt   # optional; without it PCA is used
```

The first start after a data change trains it in the background (about 30 s)
and caches the result in `data/processed/derived_similarity.json`.

To run the two servers separately: `npm run next-dev` and
`python -m uvicorn api.index:app --reload --port 8000`. To point the page at a
backend on another host set `NEXT_PUBLIC_API_URL` in `.env.local` (see
`.env.example`); the backend then needs that page's origin in
`PALPATION_CORS_ORIGINS`.

## Login

Participant data must not be open to anyone who finds the port. The committed
`data/users.json` holds a development account for each group member (`carla`,
`saad`, `khizar`, `saum`); the shared password is in the group chat. Add or
change an account with:

```bash
python scripts/add_user.py <your-name>      # venv active, from the repo root
```

Every API route except `/api/py/health` and `/api/py/auth/*` needs the session cookie the
sign-in screen sets (12 hours). Set `PALPATION_SECRET` in the backend's
environment so sign-ins survive a restart; `PALPATION_AUTH=0` switches the
check off for local development. Passwords are stored as salted PBKDF2 hashes,
never in plain text. Replace the shared development password before the tool
runs anywhere other than a group member's own machine.

## Videos

Videos live under `data/videos/` (gitignored; they are participant data and
only reach a logged-in browser through `GET /sessions/{id}/video`). The
mapping lives in `data/metadata.csv` (`video_file`, `video_offset_s`) and can
be edited from the app: the scorecard's video tile lists every clip in
`data/videos` with its recording time and length, and saves the choice and
the offset (`PUT /sessions/{id}/video`). The phone videos were never
synchronised with the sensors, so the offset (seconds added to session time
to get video time) is set by eye: scrub to the first press and adjust until
the video shows it.

`python scripts/sync_videos.py "../Data/Videos" --apply --copy-all` copies
every clip in, maps each dated session to the clip that starts nearest its
file-name time (the first of the two exams; the second clip of each pair is
left for manual assignment) and writes a first guess at the offset from a
motion cross-correlation. The undated sessions (ID002, ID014-ID019) have to be
assigned in the app. `scripts/list_videos.py` is the older manual helper.

## Tests

```bash
FAKE_DATA=1 pytest        # Windows: $env:FAKE_DATA="1"; pytest
npm test
npm run build
```

CI runs all three on every pull request to `main`.

## Data

The recordings (`Data.zip` from the lab) stay **out of git** until the
supervisor confirms they may leave Imperial systems. Unzip locally and copy
the 14 raw CSVs from `Data/Sensors/Backup/raw data/` into `data/raw/`
(ignored), then run the two scripts above. `data/metadata.csv` and
`data/processed/` are ignored too. `data/sample/` holds tiny synthetic files
in the same format for tests and demos; regenerate them with
`python scripts/make_sample_data.py`. The raw format is documented in
`api/data/README.md`.

## Contributing

See `CONTRIBUTING.md`: one branch per module, small PRs into `main`, every PR
reviewed by someone other than its author, conventional commit messages.
