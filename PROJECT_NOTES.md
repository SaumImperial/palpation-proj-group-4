# Project notes

Conventions for anyone working in this repo.
Read `README.md` and `CONTRIBUTING.md` for the long version.

## Project

Web tool for loading, processing, analysing and visualising palpation data
from the SiMMS sensorised breast model (Imperial BIOE70071, Group 4,
supervisor Prof Fernando Bello).

## Architecture (fixed; do not change without asking the team)

Four modules, forward-only pipeline:

- **A data** (`api/data/`): raw files -> validated typed `Session` objects
- **B processing** (`api/processing.py`): `Session` -> strokes, contact mask, surface pressure map
- **C analysis** (`api/analysis.py`, `api/patterns.py`, `api/ml.py`): B's output -> feature vector per session, group stats, search-pattern analysis (regions, directions, episodes), motion motifs and session similarity
- **D visualisation** (`app/`): shows everything in the web app

Rules: data only flows forward. D never parses files. C never touches raw
sensor arrays (`Session.readings`). B never reads metadata. Modules only
receive data through `Session` getters; `Session` fields are private.

## Stack

- Backend: Python 3.11, FastAPI, NumPy, SciPy, pandas, scikit-learn, Pydantic (modules A, B, C)
- Frontend: Next.js 14 (App Router) hosting a client-only React app (module D); the tree follows the Next.js + FastAPI starter `main` was created from. Plotly.js for 2D charts; three.js via react-three-fiber + drei for the 3D palpation viewer (`app/components/Viewer3D.jsx`), which reads a shared playback clock in `useFrame` and never re-renders React per frame
- Interface: JSON over HTTP under `/api/py` (Next.js proxies it to uvicorn in development, see `next.config.js`). `api/schemas.py` is the contract; a
  schema change and its `app/lib/api.js` change go in the same PR.
- Tests: pytest (`tests/`), Vitest (`app/**/*.test.js`), `next build`. CI runs all three on every PR to `main`.

## Layout

```
api/{index.py, config.py, routes.py, schemas.py, auth.py, store.py, fake.py}
api/{data/, processing.py, analysis.py, patterns.py, ml.py}   modules A, B, C
app/{layout.tsx, page.tsx, globals.css, components/, lib/}   Next.js + React (module D)
tests/   pytest.ini   requirements.txt   requirements-dev.txt   requirements-ml.txt (optional torch)
package.json   next.config.js   tsconfig.json   vitest.config.mjs
data/{raw/, processed/, sample/, metadata.csv, lumps.csv, layout_v1.csv, users.json}
scripts/   docs/   .github/workflows/ci.yml
```

## Fake mode

`FAKE_DATA=1` makes every endpoint return correctly shaped deterministic
random data for 14 sessions (`api/fake.py`). CI and teammates
without the recordings use it. Without it the backend serves the real
recordings: copy the raw CSVs to `data/raw/`, run `scripts/make_metadata.py`
then `scripts/ingest_all.py`. `/report` comes from the provisional module C
baseline (`api/analysis.py`), which consumes module B outputs
only and lists its estimates in `notes`.
`GET /analysis/features` and `/analysis/groups` give the per-session feature
table and group means (the frontend's Compare view).

Search-pattern analysis (`api/patterns.py`, `GET /sessions/{id}/patterns`,
`/path_images`) and path ML (`api/ml.py`, `GET /analysis/similarity`) apply
published methods only; `docs/analysis.md` explains each one and
`docs/references.md` lists the sources. Every response carries `notes` and
`references`, and the UI cards name the method they show, so keep the
citations when changing the code. The similarity result is slow (it trains a
small convolutional autoencoder when `torch` is installed, see
`requirements-ml.txt`; PCA otherwise) and is computed once per data state in
a start-up thread, cached in memory and in
`data/processed/derived_similarity.json`. `PALPATION_WARM_UP=0` disables the
thread (tests do), `PALPATION_NO_TORCH=1` forces PCA, `PALPATION_CAE_EPOCHS`
sets the epochs.

Run (venv active, repo root): `FAKE_DATA=1 npm run dev` starts Next.js on
3000 and uvicorn on 8000. Tests: `FAKE_DATA=1 pytest`, `npm test`, `npm run build`.

## Data rule

Participant recordings never go into git until the supervisor confirms the
data may leave Imperial systems. `data/raw/`, `data/processed/`,
`data/metadata.csv`, `*.zip` and everything outside `data/sample/` are gitignored. Commit only the
synthetic files in `data/sample/` (regenerate with `scripts/make_sample_data.py`).

Raw format (see `api/data/README.md`): headerless CSV at ~12 Hz;
17 tracker columns (time, left/right index position, quaternion, force), then
2288 pressure pad columns (44 x 52 grid, row-major) in later recordings.
Force channels have impulsive glitches; six recordings have no date; roles
and experience levels are still `unknown` in metadata.

The lab's breast model (OBJ, captured with the same tracker) is converted by
`scripts/make_mesh.py` into `data/model/breast_mesh.json` (gitignored) in the
tracker frame: `tracker = (-(mesh_y - 1649.2), -(mesh_z + 58.2), mesh_x + 5.0)`,
an estimate fitted to finger contact points (median residual 5.9 mm) until the
lab confirms it. `GET /model/mesh` serves it for the 3D view;
`analysis.under_mound_mask()` estimates palpation beneath the lifted breast
from geometry (footprint, chest-wall height, inferior side; see
`docs/analysis.md`); the viewer draws those contacts in purple (`UNDER_COLOR`
in `app/lib/playback.js`) and the Paths tab has an `under` region.
Finger-force bands (light / medium / deep) are defined once in
`api/processing.py` (`PRESSURE_BANDS_N`, provisional edges) and
served by `GET /config/pressure_bands`; the frontend colours them from
`app/lib/playback.js` (`BAND_COLORS`). `scripts/fit_session_offsets.py` adds a per-session shift (up to ~18 mm) that
`GET /sessions/{id}/path` returns as `model_offset_mm`. During palpation the
fingers flatten the silicone breasts by several centimetres, so pressing frames
lie well inside the undeformed mesh: the viewer draws the model translucent and
dents it under the fingertip rather than treating that as misalignment.

## Branches, PRs, commits

- `main` is protected. No direct pushes; PRs only, reviewed by someone other than the author.
- One branch per module: `feature/data`, `feature/processing`, `feature/analysis`, `feature/viz`.
- Only edit your own module on your branch. Never modify a teammate's code; ask them instead.
- Small PRs. Conventional commit messages: `feat(data): ...`, `fix(api): ...`, `test(frontend): ...`, `chore(ci): ...`.
- Commits are authored by the person only: no `Co-Authored-By` or other AI attribution lines.

## Login and videos

`api/auth.py`: when `data/users.json` exists (made by
`scripts/add_user.py`; the committed file holds one dev account per group member), all data routes need the signed `palpation_session`
cookie; `/health` and `/auth/*` stay public; `PALPATION_AUTH=0` disables it
(tests use this except `test_auth.py`). The frontend sends cookies on every
request and shows `LoginScreen` on 401. Videos live under `data/videos/`,
mapped in `metadata.csv` (`video_file`, `video_offset_s`), served by
`GET /sessions/{id}/video` (Range requests, login required) and played in the
scorecard in step with the clock; `GET /videos` lists the clips and
`PUT /sessions/{id}/video` saves a mapping/offset from the app's video tile.
`scripts/sync_videos.py` maps dated sessions to the clip starting nearest
their file-name time (video creation times are UTC; file names are BST).

## Design

"Obsidian clinical": dark graphite surfaces by default with a single signal-blue
accent, and an ivory light theme with the same layout. The user switches theme
from the rail (sun / moon); `useTheme()` in `app/lib/theme.js` stores the
choice in localStorage and sets `data-theme` on `<html>`. Tokens live in
`app/globals.css` (`:root` = dark, `:root[data-theme="light"]` = light);
chart colours in `PALETTE`. Finger identity is blue + circle (left) and
green + square (right), validated for colour-vision safety; palpated tissue is a
neutral lavender-grey; the three pressure bands are one warm sequential ramp
(light step always labelled); blue sequential ramp for heatmaps.

Shell: a 64 px icon rail (`Rail.jsx`: Sessions, Compare, Upload; status dot,
theme, sign out) and one content column. Pages: the sessions table
(`SessionList`), the session review (`SessionDetail`: header with metadata chips,
then three tabs (`Tabs.jsx`): Overview = `Path3DPlot` + `Viewer3D` with the
transport and force timeline inside the viewer panel, the live scorecard beside
it, then the summary tiles; Paths = `PathsTab` (pattern tiles, examination
timeline, part selector with scores / direction rose / sequence, regions over
time, transition matrix, finger path, trajectory images, similar sessions,
methods); Pressure = force statistics, signals, pad heatmap) and `CompareView`
(tabs Features / Pressure / Paths, the last being `SimilarityView`: MDS map,
distance matrix, motif gallery and per-session motif shares). Region, pattern
and cluster colours come from `app/lib/patterns.js` (Okabe-Ito set). Expert toggles live in the stage's Layers
menu. Numbers are the hero on the scorecard (one large force reading, a thin
ring for area palpated); avoid nesting boxes. Plotly charts take `baseLayout()`
so they share type, grid and margins; icons come from `Icons.jsx`.

## Working in this repo

- Keep the forward-only rule when adding code: check the module README for allowed inputs.
- Add or update a test with every change; run both test suites before committing.
- Never commit anything from `Data/` or `data/raw/`.
- Do not change `schemas.py` without updating `app/lib/api.js` and the tests.
