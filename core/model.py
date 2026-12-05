import json
import logging
import re
from pathlib import Path

import numpy as np
from catboost import CatBoostClassifier

from core.policy import decide


def current(root):
    pointer = root / "latest.txt"
    version = pointer.read_text().strip() if pointer.exists() else "initial"
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", version):
        raise ValueError("Invalid model version")
    return version


def directory(root, version):
    return root if version == "initial" else root / "versions" / version


class Detector:
    def __init__(self, root=Path("artifacts"), version=None):
        self.root = root
        self.version = version or current(root)
        path = directory(root, self.version)
        self.metrics = json.loads((path / "metrics.json").read_text())
        self.metrics["version"] = self.version
        self.model = CatBoostClassifier().load_model(str(path / "model.cbm"))
        self.sessions = np.load(root / "sessions.npy", mmap_mode="r")
        rows, width = self.sessions.shape
        if (self.metrics["test"] != rows or width != len(self.model.feature_names_)
                or self.metrics["features"] != [f"e_{i}" for i in range(width)]):
            raise ValueError("Incompatible replay data")
        self.predict(0)

    def refresh(self):
        try:
            version = current(self.root)
            if version != self.version:
                candidate = Detector(self.root, version)
                logging.info("Activated model %s", version)
                return candidate
        except Exception:
            logging.exception("Reload failed, keeping %s", self.version)
        return self

    def predict(self, index):
        if not 0 <= index < len(self.sessions):
            raise IndexError(index)
        score = float(self.model.predict_proba(self.sessions[index])[1])
        return score, decide(score, self.metrics["threshold"])
