# `data/`: where the app looks for recordings

Everything in this folder stays **out of git** (participant data and lab assets), except this
README and `users.json` (login accounts, passwords stored as salted hashes). The backend opens
this folder by default; use **Data folder…** in the toolbar to open another one.

## 1. Recordings (required)

Download the study data from the lab's Teams folder (`Data.zip`) and copy the three version
folders straight in here, keeping the lab's folder names:

```
data/
  raw data/                ID002.csv, ID003_ 08-09-2021 13-55.csv, ...
  high force filtered/     ID002_filtered.csv, ...
  Moving average filter/   ID002_filtered_MAF_pos3.csv, ...
```

The **Version** list in the toolbar switches between them. A file is a recording when its name
starts with the subject ID (`ID` + digits); anything else is skipped and listed in the banner.
The CSV format (no header row; time, finger positions, orientations and forces, then the
pressure-pad columns) is in the lab's `readme.txt` and in `api/data/io.py`.

## 2. Transcripts: what the examiner said (optional)

`data/events.csv`, one row per moment from the video transcripts. Only some subjects have one.

```
subject,sensor_time_s,video_time_s,event,side,location,note,timing
ID003,17.9,5.9,exam_start,L,,starts with left breast,word
```

`sensor_time_s` is the time in the recording file. `event` is one of `exam_start`, `side_switch`,
`lump_reported`, `axilla_check`, `exam_end`, `examiner_summary`, `instruction`, `interruption`,
`comment`. The app serves it at `GET /api/py/exams/{id}/transcript`.

## 3. Videos (optional, confidential)

### Prepare one ZIP for an authorised reviewer

If the team has already matched the clips, keep `videos.csv` next to the `videos/` folder.
Each row links an examination ID to a filename and a signed offset in seconds.
From the repository root, with the backend dependencies installed, run

```bash
python scripts/package_data.py data ../Palpation-Data.zip
```

The input folder must contain `raw data/`, `videos/` and `videos.csv` directly. Copy any clips
held elsewhere into `videos/` first. The script checks the listed clips and offsets, names
the exported clips by ID and reports how many examinations have video. It also includes
the filtered recordings, geometry, 3D mesh and height map when present. Add
`--include-events` only for a reviewed transcript table. Accounts, trainer notes,
participant profiles, model pickles and unlisted clips stay out of the ZIP.

Extract a fresh copy, follow the [playback check](../README.md#download-the-app) and verify
the timing before sharing. Keep the ZIP private. Use the project's approved storage with
access restricted to authorised recipients. Send sign-in details separately.

### Prepare clips from the original files

The session videos never go into git. Ask the group for the video folder (`Photos-1-001`) and the
two spreadsheets that link videos to recordings (`data_video_matching-EN.xlsx`, `rename_log.xlsx`),
then from the repo root (venv active; needs `ffmpeg`, macOS: `brew install ffmpeg`, and
`pip install openpyxl`):

```bash
python scripts/prepare_videos.py --matching path/to/data_video_matching-EN.xlsx \
    --rename path/to/rename_log.xlsx --source path/to/Photos-1-001
```

This writes one video per examination, `data/videos/<ID>.mp4` (repackaged, not re-encoded), and
`data/videos.csv` with each video's time offset. Only the matches the sheet rates "High" are used:
ID003 and ID005–ID011. ID002 (IMG_9499.MOV, +2 s) and ID013 (IMG_0158.MOV, +19 s) were matched by
eye in the app on 7 Dec 2026 and point at the original `.MOV` files; the notes are in
`data/videos-matching-notes.md`, next to this file. ID013 only exists in the high-force-filtered
export, which trims the start of the recording, so never "Align on first press" on it. No clip
was found for ID014–ID016, ID018 and ID019.

```
subject,video_file,video_offset_s,source_files,matched_as,reliability
ID003,ID003.mp4,-12.0,IMG_9497.MOV,2021-09-08_13-55-15.mov,High
```

`video_offset_s` is added to recording time to get video time. For example, an offset of
`-12` means video time zero coincides with recording time 12 s. In the Video panel
of the 2D or 3D view, choose "Align on first press…", then **Save**. For an examination without a confirmed
video, put the candidate clips in `data/videos/` (the original `.MOV` files work) and pick one with
"Choose a clip…"; the choice is written to this file with `matched_as` = `chosen in the app`, so it
is easy to tell from the lab's matches. Each session also has a second clip that
starts after the sensor recording ended; `--append-extra` joins it on. To keep the videos
somewhere else, set `PALPATION_VIDEOS_DIR` before starting the backend.

## 4. 3D breast model (optional, for the 3D view)

Download the lab's breast model OBJ, then from the repo root (venv active):

```bash
python scripts/make_mesh.py "path/to/full_breast_model.obj"
```

This writes `data/model/breast_mesh.json` (decimated and moved into the tracker frame). The 3D
view moves the model slightly for each recording to fit its firm presses (the model sat a little
differently in each session); that is worked out automatically, nothing to run.
`data/model/surface_heightmap.npz` (the shaded model picture in the 2D maps) comes from the
desktop-app branch: copy `desktop/data/real/surface_heightmap.npz` into `data/model/`.

## 5. Details about participants, the model and each recording (TODO)

| file | columns | used for |
|---|---|---|
| `participants.csv` | `participant_id, experience_level, job_title, years_of_practice` | experience groups, the senior reference path and averages |
| `geometry.json` | breast centres/radius, lumps, pressure-pad layout | replaces the built-in estimates in `api/config.py` |
| `exams.csv` | `file, participant_id, exam, mode` | which participant and mode each recording is |

`participants.csv` and `geometry.json` have been started with a row/entry for everything that is
needed, each value set to `TODO`. Lines starting with `#` are notes. A `TODO` (or `TBC`, `?`)
counts as "not known yet", so the app keeps working: missing breast positions fall back to the
built-in estimate, and unfinished lumps are ignored. Everything still estimated is listed under
**Estimated values** at the top right of the app.

`participants.csv` is about real people, so it stays out of git like the rest of `data/`.
`trainer_notes.json` is written here by the app when a trainer types notes in the Review tab.

## Still needed from the lab

- experience level per participant (junior / senior): `participants.csv`
- the lump positions and sizes, and the breast and pressure-pad positions: `geometry.json`
- which examination each recording is, and its mode: `exams.csv`
- confirmed videos for ID014–ID016, ID018 and ID019 (none of the clips we have fits them)
- the estimated values listed in the app (pressure bands, contact force, checklist pass marks, ...)
