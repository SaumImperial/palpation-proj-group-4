# Palpation Review: web app

The browser version of the palpation review app. TypeScript front end, Python back end.

There are two editions built from the same code:

| Edition | Start it with | Address | What it has |
|---|---|---|---|
| **Full** | `run_full.command` (Mac) / `run_full.bat` (Windows) | http://localhost:8765 | Everything: review, compare two, summary and report, all examinations, 3D view, plus jump-to, senior reference path, senior average and trainer notes |
| **Team** | `run_team.command` / `run_team.bat` | http://localhost:8766 | The agreed features 1-4 only: review with playback, summary and PDF report, 3D view |

Double-click a launcher. The first run sets up Python and builds the pages
(needs Python 3.11 and Node.js LTS, plus the internet); after that it starts in a second
and opens your browser. It opens with the study data in the desktop app's `data/real` folder (raw version); use the Version list to switch.

## How it fits together

    palpation-web/
      backend/                 Python (FastAPI)
        core.py                finds the shared logic package (see below)
        store.py               what is loaded, with cached results
        payloads.py            Python objects -> JSON
        routes_core.py         loading, one examination, surface, PDF report   (both editions)
        routes_teaching.py     table, senior average, jump-to events, notes     (full edition only)
        app.py                 builds the server; PALP_EDITION=full|team
        tests/
      frontend/                TypeScript (Vite, no framework), three.js for the 3D view
        index.html             full edition page  -> src/main.full.ts
        team.html              team edition page  -> src/main.team.ts
        src/
          api.ts               data shapes and server calls
          state.ts, app.ts     what is loaded; toolbar and tabs
          views/               review.ts, summary.ts, view3d.ts                 (both editions)
          teaching/            compare.ts, table.ts, reviewExtras.ts            (full edition only)
          widgets/             mapView, pressurePlot, playback, examPane, metricTable
          colours.ts, timeline.ts, dom.ts, style.css

**One source of truth for the maths.** The back end imports the `palpation` package from
`../desktop` (the desktop app): the same loader, processing, metrics and PDF report,
already covered by that project's tests. Column names live in `desktop/palpation/io.py`
and every threshold in `desktop/palpation/config.py`; the browser receives the settings
it needs from the server, so nothing is typed twice. If the package moves, set the
`PALPATION_CORE` environment variable to the folder that contains it.

The only calculation done in the browser is the "last X seconds" heat picture
(`src/timeline.ts`), so that playback stays smooth without a server call per frame.

**The team edition** never imports `src/teaching/` and never loads `routes_teaching.py`.
To hand teammates a copy without those parts, delete `frontend/src/teaching/`,
`frontend/src/main.full.ts`, `frontend/index.html` and `backend/routes_teaching.py`.

## Working on it

    # back end (terminal 1)
    PALP_EDITION=full .venv/bin/python -m uvicorn backend.app:app --port 8765 --reload

    # front end with live reload (terminal 2), then open http://localhost:5173 (or /team.html)
    cd frontend && npm run dev

    # checks
    .venv/bin/python -m pytest -q backend        # API tests, both editions
    cd frontend && npm run build                 # type-check + build into frontend/dist

Errors never show technical details to the user: the server answers with a plain message
and a hint, and the page shows them in a message box.

Versions used: Python 3.11, FastAPI 0.162, Node 22, TypeScript 5.6, Vite 5.4, three.js 0.169.
