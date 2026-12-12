"""ProofScore model: training (with model comparison) and prediction."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import time
from pathlib import Path

from .features import DIM_KEYS, DIM_MAX, DIMENSIONS, FEATURE_NAMES, to_vector
from .rubric import score_fractions

HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE / "models" / "proofscore_model.joblib"
METRICS_PATH = HERE / "models" / "metrics.json"
LABELLED_CSV = HERE / "data" / "labelled_projects.csv"
def candidates():
    """The algorithms compared (proposal risk table: compare multiple ML algorithms)."""
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.multioutput import MultiOutputRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return {
        "ridge_baseline": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "random_forest": RandomForestRegressor(n_estimators=120, min_samples_leaf=2, random_state=0, n_jobs=1),
        "gradient_boosting": MultiOutputRegressor(
            GradientBoostingRegressor(n_estimators=140, max_depth=3, learning_rate=0.08, subsample=0.9, random_state=0)),
    }


def load_dataset(n_synthetic: int, allow_synthetic: bool = False):
    """Load reviewed labels; synthetic labels require an explicit research opt-in."""
    import numpy as np

    if LABELLED_CSV.exists():
        X, Y = [], []
        with open(LABELLED_CSV, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                raw = {k: float(row[k]) for k in FEATURE_NAMES}
                labels = [float(row[f"y_{k}"]) for k in DIM_KEYS]
                if not all(math.isfinite(v) for v in [*raw.values(), *labels]):
                    raise ValueError("Labelled project CSV contains a non-finite value")
                if any(not 0 <= labels[i] <= DIM_MAX[k] for i, k in enumerate(DIM_KEYS)):
                    raise ValueError("Each y_<dimension> label must be between 0 and that dimension's maximum")
                X.append(raw)
                Y.append([labels[i] / DIM_MAX[k] for i, k in enumerate(DIM_KEYS)])
        if not X:
            raise ValueError("Labelled project CSV has no data rows")
        return X, np.array(Y), "human-labelled CSV"
    if not allow_synthetic:
        raise FileNotFoundError(f"{LABELLED_CSV} is required for model training; synthetic labels are not training truth")
    from . import synthetic
    X, Y = synthetic.generate(n_synthetic)
    return X, Y, "synthetic placeholder (NOT human-labelled)"


def _metrics(y_true_frac, y_pred_frac):
    import numpy as np
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

    weights = np.array(WEIGHTS)
    yt, yp = (y_true_frac * weights).sum(axis=1), (np.clip(y_pred_frac, 0, 1) * weights).sum(axis=1)  # overall /10
    return {
        "mae": float(mean_absolute_error(yt, yp)),
        "rmse": float(np.sqrt(mean_squared_error(yt, yp))),
        "r2": float(r2_score(yt, yp)),
    }


def train(n_synthetic: int = 2500, folds: int = 5, verbose: bool = True, allow_synthetic: bool = False) -> dict:
    import joblib
    import numpy as np
    from sklearn.metrics import r2_score
    from sklearn.model_selection import KFold

    t0 = time.time()
    raws, Y, source = load_dataset(n_synthetic, allow_synthetic=allow_synthetic)
    if len(raws) < folds:
        raise ValueError(f"At least {folds} labelled projects are required for {folds}-fold validation")
    X = np.array([to_vector(r) for r in raws])
    report = {}
    for name, est in candidates().items():
        oof = np.zeros_like(Y)
        for tr, te in KFold(folds, shuffle=True, random_state=1).split(X):
            m = candidates()[name]
            m.fit(X[tr], Y[tr])
            oof[te] = m.predict(X[te])
        report[name] = _metrics(Y, oof)
        report[name]["per_dimension_r2"] = {k: float(r2_score(Y[:, i], np.clip(oof[:, i], 0, 1))) for i, k in enumerate(DIM_KEYS)}
        if verbose:
            r = report[name]
            print(f"  {name:18s} CV  MAE={r['mae']:.3f}  RMSE={r['rmse']:.3f}  R2={r['r2']:.3f}  (overall points /10)")
    best = min(report, key=lambda k: report[k]["rmse"])
    final = candidates()[best]
    final.fit(X, Y)
    schema_id = hashlib.sha256("\0".join(FEATURE_NAMES).encode()).hexdigest()[:10]
    version = f"{best}-v2-{schema_id}"
    meta = {"selected": best, "version": version, "trained_on": source, "samples": len(raws), "cv_folds": folds,
            "cv_results": report, "seconds": round(time.time() - t0, 1),
            "note": "Metrics measure agreement with the supplied labels; predictive validity depends on the quality and representativeness of human-labelled projects."}
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": final, "version": version, "trained_on": source, "n": len(raws),
                 "feature_names": FEATURE_NAMES, "card": meta}, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(meta, indent=2))
    if verbose:
        print(f"  selected: {best}  ({meta['seconds']}s)  trained on: {source}")
    return meta


class ProofScoreModel:
    """Production scorer: apply the documented rubric directly to measured signals.

    The bundled estimator was trained on synthetic labels generated from this same
    rubric. Using it at runtime only approximated the rubric and risked loading a
    stale estimator after feature changes, so production scoring is now direct.
    """

    version = "transparent-rubric-v2"
    trained_on = "hand-authored rubric (not fitted to labelled data)"

    def __init__(self, path: Path | None = None):
        # `path` is kept for call-site compatibility; legacy joblib artifacts are
        # intentionally not loaded by the production scoring path.
        self.model = None

    def predict(self, raw: dict) -> dict[str, float]:
        """Return the rubric's bounded points for each measured dimension."""
        fractions = score_fractions(raw)
        return {k: round(float(fractions[k]) * DIM_MAX[k], 2) for k in DIM_KEYS}


class TrainedProofScoreModel:
    """Opt-in estimator loaded only when it was fitted to reviewed human labels."""

    def __init__(self, blob: dict):
        if blob.get("feature_names") != FEATURE_NAMES or blob.get("trained_on") != "human-labelled CSV":
            raise RuntimeError("Saved model schema or training source is invalid; retrain from reviewed labels")
        self.model = blob["model"]
        self.version = blob["version"]
        self.trained_on = blob["trained_on"]
        self.card = blob.get("card", {})

    def predict(self, raw: dict) -> dict[str, float]:
        import numpy as np

        fractions = np.clip(self.model.predict(np.array([to_vector(raw)]))[0], 0.0, 1.0)
        return {k: round(float(f) * DIM_MAX[k], 2) for k, f in zip(DIM_KEYS, fractions)}


def ensure_model(retrain_if_unloadable: bool = True):
    """Use reviewed labels only by explicit opt-in; otherwise apply the rubric."""
    if os.environ.get("ENGINE_USE_TRAINED_MODEL", "0") == "1":
        if not MODEL_PATH.exists():
            raise RuntimeError("Train a model from reviewed labels before enabling ENGINE_USE_TRAINED_MODEL")
        try:
            import joblib
        except ImportError as exc:
            raise RuntimeError("Install requirements-training.txt to load a reviewed ML model") from exc
        return TrainedProofScoreModel(joblib.load(MODEL_PATH))
    return ProofScoreModel()


def model_card(model=None) -> dict:
    if isinstance(model, TrainedProofScoreModel):
        card = dict(model.card)
        card.setdefault("version", model.version)
        card.setdefault("trained_on", model.trained_on)
        return card
    return {
        "selected": "transparent_rubric",
        "version": ProofScoreModel.version,
        "trained_on": ProofScoreModel.trained_on,
        "samples": 0,
        "cv_results": {},
        "note": "Scores apply an explicit evidence rubric. Predictive validity against human evaluators has not been established.",
    }
