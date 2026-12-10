"""Exercise the running local stack with real held-out sessions."""
import json
import time
from urllib.request import urlopen, Request


def get(url, method="GET"):
    with urlopen(Request(url, method=method), timeout=60) as response:
        return response.read()


base = "http://127.0.0.1:8000"

events = json.loads(get(base + "/simulate?count=50", "POST"))
ids = {event["id"] for event in events}
assert len(ids) == 50
for _ in range(60):
    results = [row for row in json.loads(get(base + "/predictions")) if row["id"] in ids]
    if len(results) == len(ids):
        break
    time.sleep(1)
assert {row["id"] for row in results} == ids
for row in results:
    assert (row["decision"] == "BLOCK") == (row["score"] >= row["threshold"])
assert get("http://127.0.0.1:8501/_stcore/health") == b"ok"
assert json.loads(get("http://127.0.0.1:3000/api/health"))["database"] == "ok"
print("Verified 50 replay decisions, Streamlit health and Grafana database.")
