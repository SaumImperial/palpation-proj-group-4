# Feature list and integration plan

How the two prototypes (`carla/prototype` and the `web/` folder of `desktop-app`) are combined on
`integrate-prototypes`. Carla's prototype is the skeleton (Next.js + FastAPI, the `main` layout);
features from both are moved into it.

## Decisions

| Topic | Decision |
|---|---|
| Layout | Desktop's tabs: toolbar, then a row of tabs, each tab filling the window. Report and Analysis may scroll inside their tab |
| Language | Frontend in TypeScript: Carla's `.jsx` files are converted to `.tsx` as they are moved in |
| Theme | Light only for now. Dark mode is a nice-to-have after the core features |
| Errors | Banner at the top of the page in plain words, details in the browser console and the backend terminal |
| Login | Dropped with the move to a desktop app: it runs on the user's own computer, and access to the data is controlled by who receives it (the team's SharePoint) |
| Data | A folder picker, defaulting to `data/` in the repo, with a "Browse…" button that opens Finder / Explorer. Videos in `data/videos/`. Neither goes into git; `data/README.md` says where to download them and where to put them |
| Versions | Raw / high force filtered / moving average, switched in the toolbar. Nine high-force-filtered files (ID002–ID011) were saved with 3 significant figures; their exact times and positions are restored from the matching raw file when loading |
| Trim | Toolbar option to cut the waiting time at the start and end |
| Fake data | None: the app uses the real recordings in `data/` |
| Measures | Desktop's measures (the 18 headline measures plus per-breast and per-quadrant breakdowns), in module C |
| Transcript | "What the examiner said" comes from `data/events.csv`, served by `GET /api/py/exams/{id}/transcript` |
| Videos | One video per examination in `data/videos/`, built by `scripts/prepare_videos.py` from the lab's matching spreadsheets (8 confirmed: ID003, ID005–ID011), synced to playback with the offset in `data/videos.csv`. The offset can be nudged, or set by finding the frame of the first press ("Align on first press…"), and **Save** writes it to `data/videos.csv`; "Skip to first press" jumps past the flat lead-in. An examination without a confirmed video gets its clip chosen in the same panel ("Choose a clip…", from the files in `data/videos/`, each marked with the examinations already using it), which is also written to `videos.csv` |
| Estimated values | Everything the app guessed is listed in `ESTIMATES` in `api/config.py` and shown under **Estimated values** at the top right, with what each one changes. `data/participants.csv` and `data/geometry.json` hold `TODO`s for what the lab still has to give |
| Tests | A handful covering the core: data loading, processing and measures, the API, and the frontend helpers. They use synthetic recordings, so CI needs no participant data |
| Python | 3.12 |

## Tabs

| Tab | Source | Contents |
|---|---|---|
| Visualization → 2D view (was Review) | desktop + Carla | Top-down 2D maps with heat overlay, lumps, missed areas, coverage building up during playback, pressure-pad toggle, pressure plot (force of both fingers over the whole examination, click to seek: this is the same as Carla's force timeline, so it is not shown twice), playback with trail length, "right now" readout, jump to teaching moments, a reference path (the ideal vertical strips, the route learnt from the best examiners, or any examination's path), a next-area hint, trainer notes, synced video |
| Visualization → 3D view | Carla | The react-three-fiber viewer: camera presets, zoom, layer toggles (paths, search pattern, tissue dents, palpated tint, contact points, under the breast), solid/glass/off model, finger filter, force timeline, live metrics (pressure now, surface palpated, presses so far, time at each pressure), synced video, and under it what the pressure pad under the model feels right now (the 2D view's pad layer as its own picture: head at the top, breast circles, fingertips; only when the version has pad data). The model is shifted per recording to fit its firm presses |
| Analysis → Paths | Carla | The search pattern of one examination: a timeline of episodes, thirds, areas visited and motion motifs (click a part to inspect it); the strip / circular / radial label with its scores; direction of travel as a rose; the sequence by area and time per area; moves between areas (transition table and entropies); the path as three pictures; the most similar examinations by four measures and this examination's motif mix; methods and references |
| Visualization → Compare | desktop + Carla | Five views. Side by side: 2 to 4 recordings with linked playback, aligned by time or %, measures table, B − A difference. Search patterns: any number of examinations (chips: click, All, None; or tick them in All examinations), each one's presses in order from above at one scale, with its pace in presses per minute. Pressure: the same choice of examinations, force while touching (box plots) and time at each pressure. By group: measures by experience level or mode. Similarity: a map and groups of the examinations by motif mix, overall shape, path or region sequence, the distance table, and the motion motifs with each examination's mix |
| Analysis → Report | desktop | 6-point checklist, every measure against the group median and rank, coverage maps, coverage over time, search path (the pattern label as in Paths, efficiency, lane order, distance from the ideal, with the ideal or learnt route on the map), motion motif mix, feedback, what the examiner said, PDF report and all reports as a zip |
| Analysis → Overview | desktop | One measure across all examinations, scatter of two measures, technique styles (clustering), ranking, CSV export, the expert vs novice classifier (Saad; uses the measures and the motif mix) and checks against the transcripts |
| Analysis → Route planner | Saad | A route for a new patient from the trained route model, the ideal strips or the learnt route, or drawn by hand with the mouse and scored straight away (coverage with missed areas in red, efficiency, pattern, lane order, distance from the ideal and from the model's route): breast size and position (presets or geometry.json), which breast first, playback, CSV export, how well the model does on examiners it never saw, retrain |
| All examinations | desktop + Carla | Sortable table of every measure, group averages, select to compare or open in the 2D view, CSV export |

## Backend endpoints (all under `/api/py`)

| Route | What it returns |
|---|---|
| `GET /health` | health check |
| `GET /status` | whether data is loaded, and the default folder |
| `GET /folders?path=` | sub-folders of a folder, for the folder picker |
| `POST /folders/choose?path=` | open the computer's own folder window (local only); `{path}` or `{path: null}` if cancelled |
| `POST /dataset/open` `{path, version}` | load a data folder (default `data/`) |
| `POST /dataset/version?version=` | reload the open folder in another version |
| `GET /dataset`, `GET /surface` | what is loaded; the shaded model picture |
| `GET /exams/{id}?trim=` | samples, measures, checklist, feedback, coverage maps, transcript |
| `GET /exams/{id}/pad` | pressure-pad frames (bytes) |
| `GET /exams/{id}/transcript` | what the examiner said |
| `GET /exams/{id}/events` | teaching moments to jump to |
| `GET /exams/{id}/video/info`, `GET /exams/{id}/video` | the session video, if listed in `data/videos.csv` |
| `PUT /exams/{id}/video`, `GET /videos` | keep an examination's clip and offset in `data/videos.csv`; the clips in the videos folder and who uses them |
| `GET /exams/{id}/report.pdf`, `GET /reports.zip` | PDF reports |
| `GET /table`, `GET /reference`, `GET /analysis/styles` | every examination's measures, senior average, technique styles |
| `GET /analysis/similarity` | motion motifs over every examination, and four ways of saying how alike two examinations are (motif mix, overall shape, path, region sequence) |
| `GET /exams/{id}/patterns` | search pattern (with an 'under the breast' area when the 3D model is set up): regions and their sequence, direction of travel, episodes and thirds, strip / circular / radial label |
| `GET /exams/{id}/path-images?size=` | the contact path in three views at one fixed scale (base64 PNGs) |
| `GET /analysis/ideal-path`, `GET /analysis/learned-route` | the ideal vertical-strip route; the zone route learnt from the best examiners |
| `GET /analysis/skill`, `GET /analysis/transcript-check` | expert vs novice classifier; checks against the transcripts |
| `GET /planner/model`, `POST /planner/train`, `GET /planner/study`, `POST /planner/plan`, `POST /planner/score` | route model report, retrain it (saved in `data/model/`), the study geometry, plan a route, score a hand-drawn route |
| `GET /notes/{id}`, `PUT /notes/{id}` | trainer notes |
| `GET /model/mesh` | the 3D breast model in the tracker frame |
| `GET /exams/{id}/model-offset` | how far the 3D model sat from its usual place in that recording |

## Order of work

1. ✅ Backend modules A → B → C with the measures, plus the data-folder routes
2. ✅ The tab shell with the toolbar's folder, version and trim controls
3. ✅ Review, Compare, Report, Analysis, All examinations, rewritten as React components
4. ✅ Filtered files saved with rounded numbers: exact times restored from the raw files
5. ✅ 3D view (Carla's viewer, converted to TSX); synced videos in Review and the 3D view; Compare: search patterns, pressure, by group
6. ✅ Estimated values listed in the toolbar; TODO files for the lab's missing information
7. ⬜ Feedback round
8. ✅ Tests: 40 pytest (data loading, processing and measures, search path, ML, API, desktop) and 11 Vitest (frontend helpers); CI on every pull request to main
9. ⬜ Dark mode

## Still open (not features)

- Information from the lab: experience levels, lump/breast/pad positions, mode per recording, videos for ID002 and ID014–ID019, and the estimated values
- Expert vs novice classifier: built (`api/ml/skill.py`), waiting for the experience levels
- Probable lump locations: waiting for the lump positions from the lab
- Hosting: local only, Imperial systems, or a public demo without participant data
