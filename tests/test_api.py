import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import service


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(service.app)

    @patch("service.producer")
    @patch("service.model", return_value={"test": 20})
    def test_publish(self, model, producer):
        response = self.client.post("/predict?index=4")
        self.assertEqual(response.status_code, 202)
        topic, payload = producer.return_value.send.call_args.args
        self.assertEqual(topic, service.TOPIC)
        self.assertEqual(json.loads(payload), response.json())
        self.assertEqual(set(response.json()), {"session", "id"})
        self.assertEqual(response.json()["session"], 4)

    @patch("service.model", return_value={"test": 20})
    def test_invalid(self, model):
        for path in ["/predict?index=-1", "/predict?index=20", f"/simulate?count={service.BATCH_LIMIT + 1}"]:
            self.assertEqual(self.client.post(path).status_code, 422)
