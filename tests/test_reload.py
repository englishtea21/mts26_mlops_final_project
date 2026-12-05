import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from catboost import CatBoostClassifier

from core.model import Detector
from train import publish


class ReloadTests(unittest.TestCase):
    def setUp(self):
        Path("artifacts").mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir="artifacts")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.x = np.arange(20, dtype=float).reshape(-1, 1)
        self.y = (self.x[:, 0] >= 10).astype(int)
        np.save(self.root / "sessions.npy", self.x)
        np.save(self.root / "labels.npy", self.y)
        self.stats = dict(features=["e_0"], threshold=.5, test=len(self.x))
        (self.root / "metrics.json").write_text(json.dumps(self.stats))
        self.fit(self.y).save_model(str(self.root / "model.cbm"))
        self.active = Detector(self.root)

    def fit(self, labels):
        return CatBoostClassifier(iterations=6, verbose=False, allow_writing_files=False).fit(self.x, labels)

    def publish(self, model):
        return publish(model, dict(self.stats, threshold=.9), self.x, self.y,
                       self.x, self.y, self.root)

    def test_switch_and_reject_regression(self):
        self.assertTrue(self.publish(self.active.model))
        new = self.active.refresh()
        self.assertNotEqual(new.version, self.active.version)
        self.assertEqual(new.metrics["threshold"], .9)
        self.assertFalse(self.publish(self.fit(1 - self.y)))
        self.assertIs(new.refresh(), new)

    def test_incomplete_version_keeps_previous_model(self):
        (self.root / "latest.txt").write_text("missing")
        with self.assertLogs(level="ERROR"):
            self.assertIs(self.active.refresh(), self.active)
