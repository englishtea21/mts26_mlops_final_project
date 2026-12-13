"""Exercise the running local stack with real held-out sessions."""
from os import environ as env
import json
import time
from urllib.request import urlopen, Request


def get(url, method="GET"):
    with urlopen(Request(url, method=method), timeout=60) as response:
        return response.read()


base = f"http://127.0.0.1:{env['API_PORT']}"
count = min(50, int(env["BATCH_LIMIT"]), int(env["HISTORY_LIMIT"]))

events = json.loads(get(base + f"/simulate?count={count}", "POST"))
ids = {event["id"] for event in events}
assert len(ids) == count
for _ in range(60):
    results = [row for row in json.loads(get(base + "/predictions")) if row["id"] in ids]
    if len(results) == len(ids):
        break
    time.sleep(1)
assert {row["id"] for row in results} == ids
for row in results:
    assert (row["decision"] == "BLOCK") == (row["score"] >= row["threshold"])
assert get(f"http://127.0.0.1:{env['UI_PORT']}/_stcore/health") == b"ok"
assert json.loads(get(f"http://127.0.0.1:{env['GRAFANA_PORT']}/api/health"))["database"] == "ok"
print(f"Verified {count} replay decisions, Streamlit health and Grafana database.")
