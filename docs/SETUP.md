# Getting the app running on your machine

About 15 minutes. Commands are for macOS; Windows differences are noted.

## 1. Install the tools (once)

- **Python 3.11**: `brew install python@3.11` (Windows: python.org, tick "Add to PATH")
- **Node.js 20 or newer**: `brew install node` (Windows: nodejs.org, LTS)
- **ffmpeg**, only if you want the videos: `brew install ffmpeg`

## 2. Get the code

```bash
git clone https://github.com/saumImperial/palpation-proj-group-4.git
cd palpation-proj-group-4
git checkout integrate-prototypes      # until it is merged into main
```

## 3. Install the dependencies (once)

```bash
python3.11 -m venv venv
source venv/bin/activate               # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install
```

No `python3.11` command? Use conda instead: `conda create -y -p ./.py311 python=3.11`, then
`./.py311/bin/python -m venv venv` and carry on from `source venv/bin/activate`.

## 4. Add the data (not in git; ask in the group chat for the files)

1. **Recordings** (required): from `Data.zip`, copy the three folders `raw data`,
   `high force filtered` and `Moving average filter` into `data/`.
2. **Transcripts and the shaded model picture**: they are in the desktop-app branch.
   ```bash
   mkdir -p data/model
   git show origin/desktop-app:desktop/data/real/events.csv > data/events.csv
   git show origin/desktop-app:desktop/data/real/surface_heightmap.npz > data/model/surface_heightmap.npz
   ```
3. **3D model**, for the 3D view: `python scripts/make_mesh.py "path/to/full_breast_model.obj"`
4. **Videos** (optional, confidential): get the video folder and the two spreadsheets, then
   ```bash
   python scripts/prepare_videos.py --matching path/to/data_video_matching-EN.xlsx \
       --rename path/to/rename_log.xlsx --source path/to/Photos-1-001
   ```

More detail on every file: [data/README.md](../data/README.md).

## 5. Run it

```bash
source venv/bin/activate               # every new terminal
npm run dev
```

Open http://localhost:3000 and sign in with your name (`carla`, `saad`, `khizar`, `saum`); the
password is in the group chat. Stop with Ctrl+C.

## If something goes wrong

| You see | Fix |
|---|---|
| `No module named 'fastapi'` in the terminal | the venv is not active: `source venv/bin/activate`, then `npm run dev` again |
| "The backend is not responding" in the page | same as above: the Python half did not start |
| "No recording CSV files were found" | the recordings are not in `data/` yet (step 4.1) |
| 3D view says the model is not set up | run step 4.3 |
| `Address already in use` | another `npm run dev` is still running; close it |

Tests: `python -m pytest` and `npm test`.
