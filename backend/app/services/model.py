"""Loads the trained XGBoost model and scores / explains feature rows."""
import json
import logging

import numpy as np
import pandas as pd
import xgboost as xgb

from ..config import settings
from ..labels import label

log = logging.getLogger("cybersentinel.model")


class ModelService:
    def __init__(self) -> None:
        self.model: xgb.XGBClassifier | None = None
        self.features: list[str] = []

    @property
    def ready(self) -> bool:
        return self.model is not None and bool(self.features)

    def load(self) -> None:
        if not (settings.model_file.exists() and settings.feature_list_file.exists()):
            log.warning("Model files not found in %s - scoring and explanations disabled", settings.data_dir)
            return
        self.features = json.loads(settings.feature_list_file.read_text(encoding="utf-8"))
        clf = xgb.XGBClassifier()
        clf.load_model(str(settings.model_file))
        self.model = clf
        log.info("Model loaded with %d features", len(self.features))

    def missing_columns(self, columns) -> list[str]:
        return [c for c in self.features if c not in set(columns)]

    def score(self, frame: pd.DataFrame) -> np.ndarray:
        """Risk score 0-100 for each row of a feature table."""
        if not self.ready:
            raise RuntimeError("Model not loaded")
        X = frame[self.features].astype(float)
        return np.round(self.model.predict_proba(X)[:, 1] * 100, 1)

    def explain(self, frame: pd.DataFrame, top_k: int = 6) -> list[list[dict]]:
        """Top contributing features per row (XGBoost's built-in SHAP-style contributions)."""
        if not self.ready:
            return [[] for _ in range(len(frame))]
        X = frame[self.features].astype(float)
        dm = xgb.DMatrix(X, feature_names=self.features)
        contribs = self.model.get_booster().predict(dm, pred_contribs=True)[:, :-1]  # drop bias column
        out = []
        for i in range(len(X)):
            order = np.argsort(-np.abs(contribs[i]))[:top_k]
            out.append([{
                "feature": self.features[j], "label": label(self.features[j]),
                "value": _clean(X.iloc[i, j]), "impact": round(float(contribs[i, j]), 3),
                "direction": "increases risk" if contribs[i, j] > 0 else "decreases risk",
            } for j in order])
        return out


def _clean(v):
    f = float(v)
    return int(f) if f.is_integer() else round(f, 3)


model_service = ModelService()
