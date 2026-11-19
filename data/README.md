# `data/`

| path | tracked in git | content |
|---|---|---|
| `raw/` | **no** | raw recordings from the SiMMS breast model |
| `processed/` | **no** | parquet cache written by `ingest()` |
| `metadata.csv` | **no** | one row per session: `session_id,participant_id,role,experience_level,date,raw_file,notes` |
| `lumps.csv` | yes | `lump_id,x,y,z,radius` in mm, tracker frame. Header only until the lab gives the three tumour positions (protocol: three tumours of different sizes) |
| `layout_v1.csv` | yes (once provided) | `sensor_id,x,y,z` for the 2288 pad sensors |
| `model/` | **no** | `breast_mesh.json` (the lab's breast model decimated and moved into the tracker frame by `scripts/make_mesh.py`) and `session_offsets.json` (per-session model shifts from `scripts/fit_session_offsets.py`) |
| `videos/` | **no** | session videos; map them in `metadata.csv` with `video_file` (file name) and `video_offset_s` (seconds added to session time to get video time). `scripts/list_videos.py` helps match files to sessions |
| `sample/` | yes | tiny **synthetic** files in the real format, for tests and demos |

**Still needed from the lab** (ethics protocol, SETREC v4, and the previous reports say they exist):

- experience level per participant: junior (under 1 year) or senior (over 1 year), plus role, for `metadata.csv`
- the three lump positions and radii for `lumps.csv`
- nipple positions (or the pad's placement) to replace the geometric breast-region estimate
- which of the two examinations per participant each recording is, and recording dates for the six undated files

**Data rule:** nothing recorded on real participants is committed until the
supervisor confirms the data may leave Imperial systems. Keep `Data.zip`
contents in `raw/` (ignored) or outside the repo. `data/sample/` is generated
by `scripts/make_sample_data.py` and contains no real measurements.
