# Palpation data tool

Web tool that loads, processes, analyses and visualises palpation data from the SiMMS sensorised
breast model used in clinical breast examination training. Imperial BIOE70071 Software Engineering,
Group 4, supervised by Prof Fernando Bello.

Next.js 14 (React, TypeScript) for the page, FastAPI (Python 3.12) for the data. `npm run dev`
starts both; the page calls `/api/py/*` and Next.js passes those calls to FastAPI on port 8000.
It also comes as a desktop app for macOS and Windows, which is the easiest way to use it.

## Download the app

Nothing else to install: the app and everything it needs come in one download.

1. **Download.** Open the
   **[latest release](https://github.com/SaumImperial/palpation-proj-group-4/releases/latest)** and,
   under **Assets**, click:
   - **Palpation-Review-mac.dmg** for a Mac with Apple silicon (M1 or newer) and macOS 14 or newer
   - **Palpation-Review-windows.zip** for Windows 10 or 11
2. **Install.**
   - **Mac:** open the `.dmg` and drag **Palpation Review** onto **Applications**, then open it from
     Applications. The app is not signed with a paid Apple account, so the first time macOS says it
     cannot check it for malware. Click **Done** (not Move to Bin), open **System Settings → Privacy &
     Security**, scroll down to *"Palpation Review" was blocked* and click **Open Anyway**. Open the
     app again and click **Open Anyway** once more. From then on it opens normally.
   - **Windows:** right-click the zip, choose **Extract All**, open the **Palpation Review** folder
     and double-click **Palpation Review.exe**. If Windows says it protected your PC, click
     **More info**, then **Run anyway**.
3. **Sign in** with the user name and password you were given.
4. **Connect the recordings.** Download the separate data ZIP from the team's restricted link.
   Extract it fully to a local folder. In **Data folder… → Browse…**, choose the folder containing
   `raw data/`, `videos/` and `videos.csv` together. Click **Open this folder** if prompted.
   The desktop app remembers this location.
5. **Check playback.** In **Visualization → 2D view**, select **Raw data** and **ID003**.
   With **Trim waiting time** off, move the timeline past 12 seconds and press Play.
   The same clip is available in **3D view**. Some examinations have no matched video.
   For missing clips, check that the files are downloaded locally and reopen the extracted folder.

The recordings are participant data, so they are not in this repository or in the download. The
team shares the data folder and the sign-in details separately; the folder's layout is in
[data/README.md](data/README.md).

If something goes wrong, the app writes a log: `~/Library/Application Support/Palpation Review/palpation.log`
on a Mac, `%APPDATA%\Palpation Review\palpation.log` on Windows.

## Setup (once)

To run it from the code instead (for development). Short version for group members:
**[docs/SETUP.md](docs/SETUP.md)**.

Requires **Python 3.12** and **Node.js 20 or newer**.

```bash
# macOS
brew install python@3.12 node
python3.12 -m venv venv
source venv/bin/activate
python --version            # Python 3.12.x
pip install -r requirements.txt
npm install
```

```powershell
# Windows PowerShell (Python 3.12 from python.org, tick "Add to PATH"; Node LTS from nodejs.org)
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
npm install
```

If you already have a `venv` made with another Python version, delete it and create it again.
No `python3.12` command? Either install it (`brew install python@3.12`) or use conda:
`conda create -y -p ./.py312 python=3.12` then `./.py312/bin/python -m venv venv`.
Then put the recordings in `data/` as described in **[data/README.md](data/README.md)**.

## Running

From the repo root with the venv active:

```bash
npm run dev
```

Open http://localhost:3000. The app opens `data/` straight away; **Data folder…** in the toolbar
opens another folder, **Version** switches between raw / high force filtered / moving average,
and **Trim waiting time** cuts the time before the first and after the last touch.
API docs: http://localhost:3000/docs.

To run the two servers separately: `npm run next-dev` and `npm run fastapi-dev`.

**Sign-in.** `data/users.json` holds an account for each group member (the shared password is in
the group chat). Add or change one with `python scripts/add_user.py <name>`. Set
`PALPATION_AUTH=0` to switch sign-in off on your own machine.

## Desktop app

The same app also comes as a desktop app for macOS (Apple silicon) and Windows: one window with the
backend inside, so nothing else needs installing. Using it: [Download the app](#download-the-app)
above; the website's Download page links to the same release. It signs in with the accounts in
`data/users.json`. The recordings are not inside it, so the first time it asks for the data folder
and opens it again next time. Building it and making a new release (push a version tag such as
`v1.0.1`): [`desktop/README.md`](desktop/README.md).

## Tests

```bash
pip install -r requirements-dev.txt   # once, venv active
python -m pytest                      # backend: 17 tests on small synthetic recordings
npm test                              # frontend helpers: 11 tests (Vitest)
```

Both run on every pull request to `main` (`.github/workflows/ci.yml`), together with `npm run build`.
They make their own data, so no participant recordings are needed.

**Errors** appear in a banner at the top of the page in plain words; the details are in the
browser console and in the terminal running the backend.

## How it fits together

```
api/                       BACKEND (FastAPI), every route under /api/py
  index.py                 builds the app, error handling
  config.py                folders and every threshold, in one place
  data/                    module A: read the CSVs, pad, transcripts, videos list -> typed objects
  processing.py            module B: cleaning, contact, presses, per-breast phases, pressure pad
  analysis/                module C: the measures, checklist, feedback, group stats, technique styles
  analysis/pathing.py      search path: ideal strips, direction shares, efficiency, Frechet/DTW, learnt zone route
  ml/                      motion motifs and similarity, route model, expert vs novice classifier, transcript checks
  report_pdf.py            PDF report
  model_fit.py             where the 3D model sat in each recording (display only)
  store.py, payloads.py    what is loaded (cached) and its JSON form
  routes/                  data.py, exams.py, analysis.py, planner.py, reports.py, notes.py, auth_routes.py
  auth.py, errors.py
app/                       FRONTEND (Next.js + React, TypeScript)
  page.tsx, layout.tsx, globals.css
  components/App.tsx       sign-in, then the app
  components/shell/        AppShell (toolbar, tabs, status line), FolderPicker, ErrorBanner, LoginScreen
  components/tabs/         one component per tab (index.ts groups them: Visualization = ReviewTab, View3DTab,
                           CompareTab; Analysis = AnalysisTab, PathsTab, PlannerTab, ReportTab; All examinations = ExamsTab)
  components/three/        the 3D scene (react-three-fiber), from Carla's prototype
  components/compare/      Compare views: search patterns, pressure, by group, similarity
  components/common/       shared pieces: ExamPane (maps + pressure plot), MapCanvas, PressurePlot, ChartCanvas,
                           PlaybackBar, MetricTable, Legend, ExamSelect, Check, VideoPanel, Estimate (the estimated-values panel)
  lib/api.ts               data shapes and one function per endpoint
  lib/state.ts             what is loaded (cached), read with useAppData()
  lib/playback.ts          the playback clock, read with useClock()
  lib/log.ts               banner messages + console logging
  lib/draw/                canvas drawing: the map, the pressure plot, the charts
  lib/timeline.ts, colours.ts, format.ts
data/                      recordings, transcripts, videos, 3D model (not in git, see data/README.md)
scripts/                   make_mesh.py, prepare_videos.py, add_user.py, list_videos.py
docs/FEATURES.md           the agreed feature list and integration plan
docs/analysis.md           search patterns, under the breast, motion motifs and similarity: methods and thresholds
docs/references.md         the papers those methods come from
docs/MODULES.md            what each backend module takes in and gives out
docs/SETUP.md              getting it running on your machine (short)
tests/                     pytest (backend); frontend tests sit beside their files in app/lib (*.test.ts)
```

Data flows one way: data → processing → analysis → routes → page. The browser only does the
"last X seconds" heat picture itself, so playback stays smooth.
