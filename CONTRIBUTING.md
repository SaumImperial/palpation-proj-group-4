# Contributing

## Branches

`main` is protected: no direct pushes, changes arrive by pull request only.
The initial scaffold commit was the one exception.

One long-lived branch per module, branched from `main`:

| branch | module | folder |
|---|---|---|
| `feature/data` | A data layer | `api/data/` |
| `feature/processing` | B signal processing | `api/processing.py` |
| `feature/analysis` | C analysis and ML | `api/analysis/`, `api/ml.py` |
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
- Changing what a route returns (`api/payloads.py`, `api/routes/`) means changing `app/lib/api.ts`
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

Never commit anything from `Data.zip`, the videos, or any recording of a real participant.
`.gitignore` ignores everything in `data/` except `data/README.md` and `data/users.json`.

## Before you push

```bash
python -m pytest      # backend tests (pip install -r requirements-dev.txt once)
npm test              # frontend tests
npm run build         # type-check and build
```

CI runs all three on every pull request to `main`. Add a test when you add or fix something in the
core: data loading (`tests/test_data.py`), processing and measures (`tests/test_analysis.py`), the
API (`tests/test_api.py`), or a helper in `app/lib` (`*.test.ts` beside it).
