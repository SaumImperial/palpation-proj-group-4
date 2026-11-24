# Palpation Review: web app

The browser version of the palpation review app. TypeScript front end, Python back end.

| Start it with | Address | What it has |
|---|---|---|
| `run.command` (Mac) / `run.bat` (Windows) | http://localhost:8765 | Review with playback, compare (2 to 4 recordings), report with checklist and group ranks, analysis with technique styles, all examinations, 3D view, plus jump-to, reference path and trainer notes |

Double-click the launcher. The first run sets up Python and builds the pages
(needs Python 3.11 and Node.js LTS, plus the internet); after that it starts in a second
and opens your browser. It opens with the study data in the desktop app's `data/real` folder (raw version); use the Version list to switch.

## How it fits together

    web/
      backend/                 Python (FastAPI)
        core.py                finds the shared logic package (see below)
        store.py               what is loaded, with cached results
        payloads.py            Python objects -> JSON
        routes_core.py         loading, one examination, surface, PDF report, all reports as a zip
        routes_analysis.py     technique styles (clustering)
        routes_teaching.py     table, senior average, jump-to events, notes
        app.py                 builds the server
        tests/
      frontend/                TypeScript (Vite, no framework), three.js for the 3D view
        index.html             the page  -> src/main.ts
        src/
          api.ts               data shapes and server calls
          state.ts, app.ts     what is loaded; toolbar and tabs
          views/               review.ts, summary.ts (report), analysis.ts, view3d.ts
          teaching/            compare.ts, table.ts, reviewExtras.ts
          widgets/             mapView, pressurePlot, playback, examPane, metricTable, charts
          colours.ts, timeline.ts, dom.ts, style.css

**One source of truth for the maths.** The back end imports the `palpation` package from
`../desktop` (the desktop app): the same loader, processing, metrics and PDF report,
already covered by that project's tests. Column names live in `desktop/palpation/io.py`
and every threshold in `desktop/palpation/config.py`; the browser receives the settings
it needs from the server, so nothing is typed twice. If the package moves, set the
`PALPATION_CORE` environment variable to the folder that contains it.

The only calculation done in the browser is the "last X seconds" heat picture
(`src/timeline.ts`), so that playback stays smooth without a server call per frame.

## Working on it

    # back end (terminal 1)
    .venv/bin/python -m uvicorn backend.app:app --port 8765 --reload

    # front end with live reload (terminal 2), then open http://localhost:5173
    cd frontend && npm run dev

    # checks
    .venv/bin/python -m pytest -q backend        # API tests
    cd frontend && npm run build                 # type-check + build into frontend/dist

Errors never show technical details to the user: the server answers with a plain message
and a hint, and the page shows them in a message box.

Versions used: Python 3.11, FastAPI 0.162, Node 22, TypeScript 5.6, Vite 5.4, three.js 0.169.
