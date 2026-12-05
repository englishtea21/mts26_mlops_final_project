import unittest

import numpy as np

from train import FEATURES, split


class TrainingTests(unittest.TestCase):
    def test_capture_isolation(self):
        groups = np.repeat(np.arange(100), 3)
        folds = split(np.zeros((300, len(FEATURES))), groups % 2, groups)
        self.assertGreater(len(FEATURES), 100)
        self.assertTrue(all(name.startswith("e_") for name in FEATURES))
        self.assertEqual(len(set(np.concatenate(folds))), 300)
        for i, left in enumerate(folds):
            for right in folds[i+1:]:
                self.assertTrue(set(groups[left]).isdisjoint(groups[right]))
