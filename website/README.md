# `website/`: the brochure site

The static site the marking rubric asks for ("Deliverable 2 · Website", 30 of 100 points): a
brochure for the customer, under 2,000 words, answering what it is, why choose it, does it work,
which requirements were met, and how to download and use it.

Plain HTML and CSS, no build step. Open `index.html` in a browser to preview it.

| Page | File |
|---|---|
| Home: the pitch, one screenshot, Download button | `index.html` |
| Features: each requirement and the feature that meets it | `features.html` |
| See it work: screenshots, results, customer feedback | `see-it-work.html` |
| Download and guide: Mac and Windows downloads, install steps, first five minutes | `download.html` |
| About: team, customer, what is different, what is next | `about.html` |

`images/` holds screenshots of the app running on the study data (examination IDs only, no
video frames). `style.css` uses the same palette as the app.

## Before publishing

Search the HTML for `TEAM:` — each one is a yellow placeholder the team has to fill in or delete:
a demo video, a written comment from Prof Bello, Khizar's line on the About page, a contact,
and the download link (see *Download* below). The site has to stay online, with the download,
until marks are released.

## Hosting

The site is its own Vercel project, deployed from this folder only:

1. In Vercel, **Add New → Project** and import this repository.
2. **Root Directory**: `website`. **Framework Preset**: Other. Leave the build command and
   output directory empty (there is nothing to build).
3. Deploy. Pushes to `main` that change `website/` redeploy it.

The project is on Vercel's free Hobby plan, which only deploys commits made by the project's
owner (SaumImperial). A merge or commit by anyone else shows as *Blocked*; to publish it, the
owner pushes any change to `website/` (or the team moves to a paid plan, or the repository is
made public).

## Download

The Download buttons in `download.html` point at the latest GitHub release
(`releases/latest/download/Palpation-Review-mac.dmg` and `Palpation-Review-windows.zip`). A release
is made by pushing a version tag; see `desktop/README.md`. Release files can only be downloaded by
everyone once the repository is public.

## Word count

Keep the whole site under about 2,000 words. To check (from the repo root):

```bash
python3 - <<'EOF'
import re, glob, html
n = 0
for f in glob.glob("website/*.html"):
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", open(f).read(), flags=re.S)
    n += len(html.unescape(re.sub(r"<[^>]+>", " ", t)).split())
print(n, "words")
EOF
```
