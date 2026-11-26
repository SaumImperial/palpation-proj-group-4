"""Palpation backend package (served by FastAPI, see ``index.py``).

Pipeline (forward-only): data -> processing -> analysis -> routes.

- ``data/``        module A: raw files -> validated, typed ``Session`` objects
- ``processing.py`` module B: ``Session`` -> strokes, contact mask, pressure bands, surface map
- ``analysis.py``   module C: module B outputs -> features per session, group statistics
- ``patterns.py``   module C: search pattern of one exam (regions, directions, episodes, trajectory images)
- ``ml.py``         module C: motion motifs (windows -> images -> autoencoder -> k-means) and session similarity
- ``routes.py``     HTTP routes; ``schemas.py`` is the JSON contract with the frontend
- ``auth.py``, ``store.py``, ``fake.py``, ``config.py``: login, ingested-session store, synthetic data, settings

See ``docs/`` for each module's allowed inputs and outputs.
"""
