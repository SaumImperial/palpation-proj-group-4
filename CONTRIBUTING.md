# Contributing

## Branches

`main` is protected: no direct pushes, changes arrive by pull request only.
The initial scaffold commit was the one exception.

One long-lived branch per module, branched from `main`:

| branch | module | folder |
|---|---|---|
| `feature/data` | A data layer | `api/data/` |
| `feature/processing` | B signal processing | `api/processing.py` |
| `feature/analysis` | C analysis and ML | `api/analysis.py`, `api/ml.py` |
| `feature/viz` | D visualisation | `app/` |

Cross-cutting work (API routes, schemas, CI, docs) goes on a short-lived
branch named after the change, e.g. `feature/api-heatmap` or `chore/ci-cache`.

Only edit your own module on your branch. If you need something changed in
another module (a new `Session` getter, a schema field), open an issue or ask
its owner; never edit a teammate's code on your branch.

## Pull requests

- Small PRs: one concern each, ideally under ~300 changed lines.
- Rebase or merge `main` into your branch before opening the PR; CI must be green.
- Every PR is reviewed and approved by someone other than the author before merge.
- Changing `api/schemas.py` means changing `app/lib/api.js`
  and its consumers in the same PR.
- Squash-merge, so `main` keeps one commit per PR.

## Commits

[Conventional Commits](https://www.conventionalcommits.org): `type(scope): summary`
in the imperative, under 72 characters.

| type | use for |
|---|---|
| `feat` | new behaviour |
| `fix` | bug fix |
| `test` | tests only |
| `docs` | docs only |
| `refactor` | no behaviour change |
| `chore` | tooling, CI, dependencies |

Scopes: `data`, `processing`, `analysis`, `api`, `frontend`, `ci`, `docs`.
Examples: `feat(data): parse raw tracker CSV`, `test(api): cover heatmap shape`,
`chore(ci): cache npm`.

Commits carry the author's own name only: no `Co-Authored-By` or AI
attribution trailers.

## Data

Never commit anything from `Data.zip` or any recording of a real participant.
`.gitignore` blocks `data/raw/`, `data/processed/`, `data/metadata.csv`,
`*.zip` and everything outside `data/sample/`; if you need a file for a test, generate a synthetic one
in `data/sample/` via `scripts/make_sample_data.py`.

## Before you push

```bash
FAKE_DATA=1 pytest
npm test
npm run build
```
