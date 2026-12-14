from os import environ as env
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
TOPIC = env["KAFKA_TOPIC"]
BATCH_LIMIT = int(env["BATCH_LIMIT"])
decisions = Counter("session_decisions", "Replay results", ["decision"])
latency = Histogram(
    "inference_seconds", "Model inference time",
    buckets=(0.00005, 0.0001, 0.00015, 0.0002, 0.0003, 0.0005, 0.00075,
             0.001, 0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.5, 1),
)


@lru_cache
def producer():
    return KafkaProducer(bootstrap_servers=f"kafka:{env['KAFKA_PORT']}", acks="all")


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
    producer().send(TOPIC, json.dumps(event).encode()).get(timeout=int(env["KAFKA_TIMEOUT_SECONDS"]))
    return event


@app.post("/simulate", status_code=202)
def simulate(count: int = Query(min(20, BATCH_LIMIT), ge=1, le=BATCH_LIMIT)):
    return [predict(i) for i in random.sample(range(model()["test"]), count)]


def query(sql, args=()):
    with closing(psycopg2.connect("")) as db, db, db.cursor() as cur:
        cur.execute(sql, args)
        if cur.description:
            return [dict(zip([c.name for c in cur.description], row)) for row in cur.fetchall()]


@app.get("/predictions")
def history():
    return query("SELECT * FROM predictions ORDER BY created DESC LIMIT %s", (int(env["HISTORY_LIMIT"]),))


@app.get("/predictions/{event_id}")
def result(event_id: UUID):
    rows = query("SELECT * FROM predictions WHERE id=%s", (str(event_id),))
    return rows[0] if rows else {"status": "pending"}


@app.get("/analytics")
def analytics():
    return query("SELECT * FROM hourly ORDER BY bucket DESC LIMIT %s", (int(env["ANALYTICS_HOURS"]),))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    audit = logging.getLogger("gateway")
    audit.setLevel(logging.INFO)
    audit.propagate = False
    log = RotatingFileHandler("artifacts/decisions.log", maxBytes=int(env["LOG_MAX_BYTES"]),
                              backupCount=int(env["LOG_BACKUPS"]))
    log.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    audit.addHandler(log)
    audit.addHandler(logging.StreamHandler())
    detector = Detector()
    query("""ALTER TABLE predictions
             ADD COLUMN IF NOT EXISTS model_version text NOT NULL DEFAULT 'initial',
             ADD COLUMN IF NOT EXISTS threshold double precision""")
    labels = np.load("artifacts/labels.npy")
    for decision in ("ALLOW", "BLOCK"):
        decisions.labels(decision)
    start_http_server(int(env["WORKER_METRICS_PORT"]))
    consumer = KafkaConsumer(TOPIC, bootstrap_servers=f"kafka:{env['KAFKA_PORT']}", group_id=env["KAFKA_GROUP"],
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
