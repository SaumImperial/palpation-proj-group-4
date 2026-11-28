"""Palpation backend (FastAPI, see index.py). Forward-only pipeline:

- data/          module A: raw files -> typed Examination / Dataset objects
- processing.py  module B: cleaning, contact, presses, per-breast phases, pressure pad
- analysis/      module C: the measures, checklist, feedback, group statistics, technique styles
- ml/           module C: motion motifs and similarity, route model, expert vs novice classifier, transcript checks
- report_pdf.py  PDF report for one examination
- store.py       what is loaded, with cached results; payloads.py turns them into JSON
- routes/        HTTP routes, all under /api/py
- auth.py, config.py, errors.py
"""
