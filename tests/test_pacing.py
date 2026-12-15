import unittest
from unittest.mock import patch

from core.replay import Replay


class PacingTests(unittest.TestCase):
    @patch("core.replay.requests.Session")
    @patch("core.replay.random.gauss", side_effect=[1.2, -0.1])
    @patch("core.replay.monotonic", side_effect=[0, 0.2, 1.2, 1.4, 1.4])
    def test_spacing(self, clock, gauss, session):
        job = Replay("http://api", 10, 3, 1, 5)
        with patch.object(job.stop, "wait", return_value=False) as wait:
            job.run()
        self.assertEqual(job.sent, 3)
        self.assertEqual(len(set(job.indices)), 3)
        gauss.assert_called_with(1, 0.1)
        self.assertEqual([call.args[0] for call in wait.call_args_list], [1, 0])
        self.assertEqual(session.return_value.__enter__.return_value.post.call_count, 3)

    @patch("core.replay.requests.Session")
    def test_stop_during_wait(self, session):
        job = Replay("http://api", 5, 5, 1, 5)
        with patch.object(job.stop, "wait", return_value=True):
            job.run()
        self.assertEqual(job.sent, 1)
