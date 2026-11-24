"""Module C (continued): machine-learning models on the palpation feature table.

Allowed inputs: the per-session feature vectors and group labels produced by
``analysis.py`` (``session_features``, ``FEATURE_NAMES``). Nothing here may
read raw files or module B outputs directly.

Planned contents (not started yet):

- clustering of search patterns (k-means / VAE, following Ding's 2024 report)
- a junior-vs-senior classifier on the feature table with cross-validation
- lump-detection scoring once ``data/lumps.csv`` has real positions

Each model returns plain dicts so ``routes.py`` can serialise them through
``schemas.py`` without importing scikit-learn itself.
"""

from __future__ import annotations

__all__: list[str] = []
