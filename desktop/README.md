# `desktop/`: the desktop app

The web app packed as a desktop app for macOS (Apple silicon, macOS 14 or newer) and Windows 10/11:
one window, nothing else to install. The website's Download page links to the latest GitHub release.

## How it works

- `launcher.py` starts the FastAPI backend on `127.0.0.1`, on a free port the system picks (never one
  another program uses), serves the built front end from the same address and shows it in a window
  (pywebview: WebKit on a Mac, Edge WebView2 on Windows).
- Sign-in uses `data/users.json`, which is packed into the app. A sign-in lasts until the app closes.
- The recordings are not packed. The first time, the app asks for the data folder. It then uses that
  folder's `model/` and `videos/` too, and opens the same folder next time.
- Settings (`settings.json`) and the log (`palpation.log`) are kept in
  `~/Library/Application Support/Palpation Review` on a Mac and `%APPDATA%\Palpation Review` on Windows.
- Downloads (PDF report, all reports, CSV tables) open a Save window. A link that opens a new tab
  would go to the web browser, which is not signed in, so download links use `download` instead.

## Build it on your own computer

A Mac builds the Mac app and Windows builds the Windows app. From the repository root, once:

```bash
python3.12 -m venv .venv-desktop
.venv-desktop/bin/pip install -r requirements.txt -r desktop/requirements.txt
npm ci
```

Then, each time:

```bash
.venv-desktop/bin/python desktop/build.py
```

On Windows (PowerShell) use `py -3.12 -m venv .venv-desktop`, `.venv-desktop\Scripts\pip` and
`.venv-desktop\Scripts\python` instead. It takes a few minutes and makes
`desktop/dist/Palpation-Review-mac.dmg` (or `Palpation-Review-windows.zip`), with the app beside it.

To try it without packing: `PALPATION_DESKTOP=1 npx next build`, then
`.venv-desktop/bin/python desktop/launcher.py`.

## Release it

GitHub Actions builds both (`.github/workflows/desktop.yml`):

- On a pull request that changes `desktop/`, or from **Actions → Desktop app → Run workflow**, the two
  files are kept on the run under **Artifacts**, for testing.
- Pushing a version tag also publishes them as a GitHub release, which the website's Download buttons
  point at:

```bash
git tag v1.0.0
git push origin v1.0.0
```

Release files can only be downloaded by everyone once the repository is public.

## Good to know

- The app is not signed (that needs a paid Apple developer account and a Windows certificate), so
  macOS and Windows warn the first time it opens. The website's Download page says what to click.
- `scikit-learn` is pinned in `requirements.txt` here to the version that trained
  `data/model/route_model.pkl`. Another version cannot load that file, so the planner would train
  again and overwrite the model and its report in the data folder.
- Windows needs the Microsoft Edge WebView2 Runtime, which Windows 11 and an up-to-date Windows 10
  already have.
