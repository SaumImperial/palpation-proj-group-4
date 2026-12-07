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
| Download and guide: zip link, install steps, first five minutes | `download.html` |
| About: team, customer, what is different, what is next | `about.html` |

`images/` holds screenshots of the app running on the study data (examination IDs only, no
video frames). `style.css` uses the same palette as the app.

## Before publishing

Search the HTML for `TEAM:` — each one is a yellow placeholder the team has to fill in or delete:
a demo video, a written comment from Prof Bello, Khizar's line on the About page, a contact,
and the download link (the GitHub zip only works once the repository is public; a release
attached to the `v1.0-submission` tag is the better target). The site has to stay online, with
the download, until marks are released.

## Hosting

**GitHub Pages (recommended, free).** The workflow in `.github/workflows/pages.yml` publishes
this folder whenever `main` changes it. Once, in the repository settings, under *Pages*, set
*Source* to **GitHub Actions**; the site then appears at
`https://saumimperial.github.io/palpation-proj-group-4/`. Pages on a private repository needs a
paid plan, so make the repository public first (the rubric requires that anyway).

**Second Vercel project (alternative).** Import the same repository again in Vercel, set the
*Root Directory* to `website`, and *Framework Preset* to *Other*. No build command, output
directory `.`. This is separate from the existing Vercel project that serves the app.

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
