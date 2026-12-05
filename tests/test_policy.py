import unittest

from core.policy import decide


class PolicyTests(unittest.TestCase):
    def test_boundary(self):
        self.assertEqual(decide(.49, .5), "ALLOW")
        self.assertEqual(decide(.5, .5), "BLOCK")
        self.assertEqual(decide(.51, .5), "BLOCK")

    def test_invalid(self):
        for value in [float("nan"), -1, 2]:
            with self.assertRaises(ValueError):
                decide(value, .5)
            with self.assertRaises(ValueError):
                decide(.5, value)
