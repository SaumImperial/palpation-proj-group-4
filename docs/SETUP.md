# Getting the app running on your machine

About 15 minutes. Commands are for macOS; Windows differences are noted.

> **Already set up before 27 Nov?** The project moved to Python 3.12 and everything is now on
> `main`. Do step 1, then run this in the project folder and go to step 5:
>
> ```bash
> git checkout main && git pull
> rm -rf venv && python3.12 -m venv venv   # Windows: Remove-Item -Recurse venv; py -3.12 -m venv venv
> source venv/bin/activate                 # Windows: .\venv\Scripts\Activate.ps1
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
python3.12 -m venv venv                  # Windows: py -3.12 -m venv venv
source venv/bin/activate                 # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install
```

## 4. Add the data (not in git)

Download `palpation-data.zip` from the link Saum shares in the group's Teams/OneDrive, then unzip
it **from the terminal** in the project folder (double-clicking it in Finder makes a second
`data 2` folder instead):

```bash
unzip ~/Downloads/palpation-data.zip     # Windows: tar -xf $HOME\Downloads\palpation-data.zip
```

You should now have `palpation-proj-group-4/data/raw data/`. This is participant data: keep it on
your own machine, and do not upload it anywhere else (git already ignores `data/`).

Keep the data in the repo's `data/` folder: the app opens it by itself every time it starts, and
it does not remember any other folder. If your copy is somewhere else, move its contents in once,
for example `mv ~/Desktop/palpation-data/* data/` (Windows: `Move-Item $HOME\Desktop\palpation-data\* data\`).

## 5. Run it

```bash
source venv/bin/activate                 # every new terminal (Windows: .\venv\Scripts\Activate.ps1)
npm run dev
```

Open http://localhost:3000 and sign in with your first name in lower case (`carla`, `saad`,
`khizar`, `saum`); the password is in the group chat. The data in `data/` opens by itself. To look at
another folder for this session only, click **Data folder…**, then **Browse…**. Stop the app with Ctrl+C.

## If something goes wrong

| You see | Fix |
|---|---|
| `python3.12: command not found` | step 1 was skipped: `brew install python@3.12` |
| `No module named 'fastapi'`, or "The backend is not responding" in the page | the venv is not active: `source venv/bin/activate`, then `npm run dev` again |
| `python --version` (with the venv active) is not 3.12 | an old venv: rebuild it as in the box at the top |
| Windows: "running scripts is disabled on this system" | run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again |
| "No recording CSV files were found" | the zip went to the wrong place: you need `palpation-proj-group-4/data/raw data/` |
| `Address already in use` | another `npm run dev` is still running; close it |

Tests (with the venv active): `python -m pytest` and `npm test`.
