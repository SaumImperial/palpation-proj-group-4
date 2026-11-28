"""Expert vs novice classifier, ready for the experience levels from the lab.

Features: a few technique measures plus each examination's motion-motif mix (share of its 5 s windows in
each motif, from api/ml/similarity.py), the way surgical-skill studies use how often each gesture is used. Tested honestly for a small study:
- leave one examiner out (all of an examiner's recordings are left out together)
- compared with guessing the bigger group and with coverage alone
- a permutation test: the same pipeline on shuffled labels, to show the result is not luck

Until data/participants.csv gives junior/senior levels it reports what it is waiting for.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .. import config

MEASURES = {
    "coverage_total_pct": "Area palpated",
    "exam_time_s": "First to last touch",
    "mean_force": "Mean pressure",
    "deep_pct": "Time at deep pressure",
    "coverage_per_min": "Area covered per minute",
    "revisit_pct": "Going back over areas",
    "path_efficiency_pct": "Path efficiency",
    "strip_order_pct": "Lane order",
    "force_cv_pct": "Force variation",
    "speed_cv_pct": "Speed variation",
}
LEVELS = ("junior", "senior")                 # senior = the positive class


def feature_frame(table: pd.DataFrame, motifs: dict | None) -> tuple[pd.DataFrame, dict[str, str]]:
    """One row per examination: who, level, the measures and the motif mix. Also the plain name of each column.
    `motifs` is the "motifs" part of similarity.analyse (k and the mix per examination)."""
    names = dict(MEASURES)
    cols = ["exam_id", "participant_id", "level", *[m for m in MEASURES if m in table.columns]]
    frame = table[cols].copy()
    mix = (motifs or {}).get("mix", {})
    for k in range((motifs or {}).get("k", 0) if mix else 0):
        key = f"motif_{k + 1}_pct"
        names[key] = f"Motif mix: motif {k + 1}"
        frame[key] = [100.0 * mix[e][k] if e in mix and k < len(mix[e]) else np.nan for e in frame["exam_id"]]
    return frame, names


def _model():
    from sklearn.impute import SimpleImputer       # scikit-learn is imported only when the classifier runs
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                         LogisticRegression(C=config.SKILL_C, class_weight="balanced", max_iter=2000))


def _leave_one_out(x: np.ndarray, y: np.ndarray, groups: np.ndarray, make) -> np.ndarray:
    """Probability of 'senior' for every examination, each from a model that never saw that examiner."""
    prob = np.full(len(y), np.nan)
    for g in np.unique(groups):
        test = groups == g
        if len(np.unique(y[~test])) < 2:
            continue
        prob[test] = make().fit(x[~test], y[~test]).predict_proba(x[test])[:, 1]
    return prob


def _scores(y: np.ndarray, prob: np.ndarray) -> dict:
    from sklearn.metrics import balanced_accuracy_score, roc_auc_score
    ok = np.isfinite(prob)
    pred = (prob[ok] >= 0.5).astype(int)
    return {"balanced_accuracy": float(balanced_accuracy_score(y[ok], pred)),
            "auc": float(roc_auc_score(y[ok], prob[ok])) if len(np.unique(y[ok])) == 2 else None,
            "correct": int((pred == y[ok]).sum()), "tested": int(ok.sum())}


def evaluate(frame: pd.DataFrame, names: dict[str, str], shuffles: int = config.SKILL_SHUFFLES, seed: int = 0) -> dict:
    features = [c for c in frame.columns if c in names]
    labelled = frame[frame["level"].isin(LEVELS)]
    counts = {lvl: int((labelled["level"] == lvl).sum()) for lvl in LEVELS}
    base = {"features": [{"key": f, "name": names[f]} for f in features], "counts": counts,
            "unlabelled": int(len(frame) - len(labelled))}
    if min(counts.values()) < config.SKILL_MIN_PER_GROUP:
        return {**base, "ready": False,
                "reason": f"Needs at least {config.SKILL_MIN_PER_GROUP} junior and {config.SKILL_MIN_PER_GROUP} senior "
                          f"examinations; found {counts['junior']} junior and {counts['senior']} senior."}

    x = labelled[features].to_numpy(float)
    y = (labelled["level"] == "senior").to_numpy(int)
    groups = labelled["participant_id"].astype(str).to_numpy()
    prob = _leave_one_out(x, y, groups, _model)
    main = _scores(y, prob)

    coverage = labelled[["coverage_total_pct"]].to_numpy(float)
    # a random forest was tried and left out: with 14 examinations its score swung from 64% to 86% with the
    # number of trees, and shuffled labels alone reached 79%
    compared = {
        "Logistic regression, all features": main,
        "Coverage alone": _scores(y, _leave_one_out(coverage, y, groups, _model)),
        "Guess the bigger group": {"balanced_accuracy": 0.5, "auc": 0.5, "correct": int(max(y.sum(), len(y) - y.sum())),
                                   "tested": int(len(y))},
    }
    rng = np.random.default_rng(seed)
    null = []
    for _ in range(shuffles):
        fake = rng.permutation(y)
        null.append(_scores(fake, _leave_one_out(x, fake, groups, _model))["balanced_accuracy"])
    null = np.array(null)

    fit = _model().fit(x, y)
    coef = fit[-1].coef_[0]
    order = np.argsort(-np.abs(coef))
    return {**base, "ready": True, "examinations": int(len(y)), "compared": compared,
            "permutation_p": float((np.sum(null >= main["balanced_accuracy"]) + 1) / (len(null) + 1)),
            "shuffled_mean": float(null.mean()), "shuffles": shuffles,
            "weights": [{"name": names[features[i]], "weight": float(coef[i]),
                         "direction": "higher in seniors" if coef[i] > 0 else "higher in juniors"} for i in order],
            "predictions": [{"exam_id": e, "level": lvl, "p_senior": None if not np.isfinite(p) else float(p)}
                            for e, lvl, p in zip(labelled["exam_id"], labelled["level"], prob)]}


if __name__ == "__main__":
    from ..store import Store
    store = Store()
    store.open(config.DATA_DIR, config.DEFAULT_VERSION)
    frame, names = feature_frame(store.table(), store.similarity()["motifs"])
    r = evaluate(frame, names)
    print(f"{len(r['features'])} features: " + ", ".join(f["name"] for f in r["features"]))
    if not r["ready"]:
        print("Not ready:", r["reason"])
    else:
        for name, s in r["compared"].items():
            print(f"  {name:36s} balanced accuracy {s['balanced_accuracy']:.2f}  AUC {s['auc'] if s['auc'] is None else round(s['auc'], 2)}")
        print(f"  permutation p = {r['permutation_p']:.3f} (shuffled labels average {r['shuffled_mean']:.2f})")
