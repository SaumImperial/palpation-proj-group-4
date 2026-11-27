# Getting the app running on your machine

About 15 minutes. Commands are for macOS; Windows differences are noted.

> **Already set up before 27 Nov?** The project moved from Python 3.11 to 3.12 and everything is
> now on `main`. Run this once in the project folder, then carry on from step 5:
>
> ```bash
> brew install python@3.12               # Windows: install 3.12 from python.org
> git checkout main && git pull
> rm -rf venv && python3.12 -m venv venv  # Windows: py -3.12 -m venv venv
> source venv/bin/activate                # Windows: .\venv\Scripts\Activate.ps1
> pip install -r requirements-dev.txt
> npm install
> ```
>
> Your `data/` folder stays as it is.

## 1. Install the tools (once)

- **Python 3.12**: `brew install python@3.12` (Windows: python.org, tick "Add to PATH")
- **Node.js 20 or newer**: `brew install node` (Windows: nodejs.org, LTS)

## 2. Get the code

```bash
git clone https://github.com/saumImperial/palpation-proj-group-4.git
cd palpation-proj-group-4
```

## 3. Install the dependencies (once)

```bash
python3.12 -m venv venv
source venv/bin/activate               # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install
```

No `python3.12` command? Use conda instead: `conda create -y -p ./.py312 python=3.12`, then
`./.py312/bin/python -m venv venv` and carry on from `source venv/bin/activate`.

## 4. Add the data (not in git)

Download `palpation-data.zip` from the link Saum shares in the group's Teams/OneDrive and unzip
it inside the `palpation-proj-group-4` folder, so you end up with `palpation-proj-group-4/data/`
holding the recordings, transcripts, 3D model and videos.

This is participant data: keep it on your own machine, and do not upload it anywhere else or
commit it (git already ignores `data/`).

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
| "No recording CSV files were found" or the 3D model is missing | the zip was unzipped in the wrong place: you should have `palpation-proj-group-4/data/raw data/` |
| `python --version` (with the venv active) shows 3.11 or anything other than 3.12 | the venv is from the old setup: rebuild it as in the box at the top |
| `Address already in use` | another `npm run dev` is still running; close it |

Tests: `python -m pytest` and `npm test`.
