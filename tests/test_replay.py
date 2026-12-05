import unittest
from pathlib import Path

import numpy as np

from core.model import Detector


@unittest.skipUnless(Path("artifacts/metrics.json").exists(), "Train the model first")
class ReplayTests(unittest.TestCase):
    def test_bundle(self):
        detector = Detector()
        y = np.load("artifacts/labels.npy")
        metrics = detector.metrics
        self.assertEqual(detector.sessions.shape, (len(y), len(metrics["features"])))
        scores = detector.model.predict_proba(detector.sessions)[:, 1]
        blocked = scores >= metrics["threshold"]
        self.assertEqual(int(sum(blocked & (y == 0))), metrics["false_positives"])
        self.assertEqual(int(sum(~blocked & (y == 1))), metrics["missed"])
        for index in [0, 100]:
            score, action = detector.predict(index)
            self.assertAlmostEqual(scores[index], score)
            self.assertEqual(action, "BLOCK" if blocked[index] else "ALLOW")
