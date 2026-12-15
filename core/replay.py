import random
from threading import Event, Thread
from time import monotonic

import requests


class Replay:
    def __init__(self, api, population, count, mean, timeout):
        self.indices = random.sample(range(population), count)
        self.api = api
        self.mean = mean
        self.timeout = timeout
        self.sent = 0
        self.error = None
        self.stop = Event()
        self.thread = Thread(target=self.run, daemon=True)

    def run(self):
        try:
            with requests.Session() as client:
                for index in self.indices:
                    if self.stop.is_set():
                        return
                    start = monotonic()
                    response = client.post(f"{self.api}/predict", params={"index": index},
                                           timeout=self.timeout)
                    response.raise_for_status()
                    self.sent += 1
                    if self.sent < len(self.indices):
                        gap = random.gauss(self.mean, self.mean * 0.1)
                        if self.stop.wait(max(0, gap - (monotonic() - start))):
                            return
        except requests.RequestException as exc:
            self.error = str(exc)
