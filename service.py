import json
import logging
import random
from logging.handlers import RotatingFileHandler
from contextlib import closing
from functools import lru_cache
from threading import Lock
from uuid import UUID, uuid4

import numpy as np
import psycopg2
from fastapi import FastAPI, HTTPException, Query
from kafka import KafkaConsumer, KafkaProducer
from prometheus_client import Counter, Histogram, make_asgi_app, start_http_server

from core.model import Detector

app = FastAPI(title="VPN session replay")
app.mount("/metrics", make_asgi_app())
TOPIC = "sessions"
decisions = Counter("session_decisions", "Replay results", ["decision"])
latency = Histogram("inference_seconds", "Model inference time")


@lru_cache
def producer():
    return KafkaProducer(bootstrap_servers="kafka:9092", acks="all")


model_lock = Lock()
api_detector = None


@app.get("/model")
def model():
    global api_detector
    with model_lock:
        api_detector = api_detector.refresh() if api_detector else Detector()
        return api_detector.metrics


@app.post("/predict", status_code=202)
def predict(index: int = Query(ge=0)):
    if index >= model()["test"]:
        raise HTTPException(422, "Unknown session")
    event = dict(id=str(uuid4()), session=index)
    producer().send(TOPIC, json.dumps(event).encode()).get(timeout=10)
    return event


@app.post("/simulate", status_code=202)
def simulate(count: int = Query(20, ge=1, le=500)):
    return [predict(i) for i in random.sample(range(model()["test"]), count)]


def query(sql, args=()):
    with closing(psycopg2.connect("")) as db, db, db.cursor() as cur:
        cur.execute(sql, args)
        if cur.description:
            return [dict(zip([c.name for c in cur.description], row)) for row in cur.fetchall()]


@app.get("/predictions")
def history():
    return query("SELECT * FROM predictions ORDER BY created DESC LIMIT 500")


@app.get("/predictions/{event_id}")
def result(event_id: UUID):
    rows = query("SELECT * FROM predictions WHERE id=%s", (str(event_id),))
    return rows[0] if rows else {"status": "pending"}


@app.get("/analytics")
def analytics():
    return query("SELECT * FROM hourly ORDER BY bucket DESC LIMIT 168")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    audit = logging.getLogger("gateway")
    audit.setLevel(logging.INFO)
    audit.propagate = False
    log = RotatingFileHandler("artifacts/decisions.log", maxBytes=5_000_000, backupCount=3)
    log.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    audit.addHandler(log)
    audit.addHandler(logging.StreamHandler())
    detector = Detector()
    query("""ALTER TABLE predictions
             ADD COLUMN IF NOT EXISTS model_version text NOT NULL DEFAULT 'initial',
             ADD COLUMN IF NOT EXISTS threshold double precision""")
    labels = np.load("artifacts/labels.npy")
    start_http_server(9100)
    consumer = KafkaConsumer(TOPIC, bootstrap_servers="kafka:9092", group_id="detector",
                             enable_auto_commit=False, auto_offset_reset="earliest",
                             max_poll_records=1)
    for message in consumer:
        event = json.loads(message.value)
        index = event["session"]
        detector = detector.refresh()
        with latency.time():
            score, decision = detector.predict(index)
        rows = query("""INSERT INTO predictions(id, session, score, decision, vpn, model_version, threshold)
                        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
                     (event["id"], index, score, decision, bool(labels[index]),
                      detector.version, detector.metrics['threshold']))
        if rows:
            decisions.labels(decision).inc()
            audit.info("request=%s version=%s decision=%s score=%.6f threshold=%.6f",
                       event["id"], detector.version, decision, score, detector.metrics["threshold"])
        consumer.commit()
