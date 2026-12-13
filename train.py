from os import environ as env
import argparse
import json
import fcntl
from uuid import uuid4
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from catboost import CatBoostClassifier, CatBoostError
from sklearn.metrics import confusion_matrix, roc_curve, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

from core.model import Detector, directory
from dataset import source

FEATURES = [f'e_{i}' for i in range(128)]
OUT = Path('artifacts')


def load():
    table = pq.ParquetFile(source())
    names = table.read(columns=['pcap_file', 'vpn_mode']).to_pandas()
    assert set(names.vpn_mode) == {'vpn', 'novpn'}
    sample = names.groupby('pcap_file').sample(frac=0.08, random_state=42).sort_index()
    batches = []
    start = 0
    for batch in table.iter_batches(32768, columns=FEATURES):
        end = start + len(batch)
        idx = sample.index[(sample.index >= start) & (sample.index < end)]
        batches.append(batch.take(idx.to_numpy() - start).to_pandas())
        start = end
    x = np.vstack(batches)
    _, keep = np.unique(x, axis=0, return_index=True)
    return x[keep], (sample.vpn_mode.to_numpy()[keep] == 'vpn').astype(int), sample.pcap_file.to_numpy()[keep]


def split(x, y, groups):
    folds = StratifiedGroupKFold(5)
    test, val, *train = [i for _, i in folds.split(x, y, groups)]
    return np.concatenate(train), val, test


def publish(model, stats, x_val, y_val, sessions, labels, root=OUT):
    version = uuid4().hex
    path = directory(root, version)
    path.mkdir(parents=True)
    model.save_model(str(path / "model.cbm"))
    score = float(roc_auc_score(y_val, model.predict_proba(x_val)[:, 1]))
    with (root / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not (root / "metrics.json").exists():
            raise ValueError("Missing initial model")
        previous = Detector(root)
        if not (np.array_equal(previous.sessions, sessions) and
                np.array_equal(np.load(root / "labels.npy"), labels)):
            raise ValueError("Replay set changed, cannot reuse session IDs")
        baseline = float(roc_auc_score(y_val, previous.model.predict_proba(x_val)[:, 1]))
        report = dict(stats, version=version, previous=previous.version,
                      validation_auc=score, previous_validation_auc=baseline)
        (path / "metrics.json").write_text(json.dumps(report, indent=2))
        Detector(root, version)
        if not score >= baseline:
            print(f"Rejected {version}: {score} < {baseline}")
            return False
        pointer = root / f".latest-{version}"
        pointer.write_text(version + "\n")
        pointer.replace(root / "latest.txt")
        print(f"Published {version}: {score} >= {baseline}")
        return True


def ensure_model():
    try:
        active = Detector(OUT)
        labels = np.load(OUT / "labels.npy", mmap_mode="r")
        if labels.shape != (len(active.sessions),):
            raise ValueError("Incompatible replay labels")
    except (OSError, ValueError, TypeError, KeyError, IndexError, EOFError, CatBoostError) as error:
        print(f"Training default model: {error}", flush=True)
        main(bootstrap=True)
    else:
        print(f"Reusing model {active.version}")


def main(bootstrap=False):
    OUT.mkdir(exist_ok=True)
    x, y, groups = load()
    train, val, test = split(x, y, groups)
    print([np.bincount(y[i]) for i in (train, val, test)])
    model = CatBoostClassifier(iterations=int(env["MODEL_ITERATIONS"]),
                               depth=int(env["MODEL_DEPTH"]), random_seed=int(env["MODEL_SEED"]),
                               thread_count=int(env["MODEL_THREADS"]), allow_writing_files=False, verbose=40)
    model.fit(x[train], y[train], eval_set=(x[val], y[val]), early_stopping_rounds=int(env["EARLY_STOPPING_ROUNDS"]))
    fpr, recall, thresholds = roc_curve(y[val], model.predict_proba(x[val])[:, 1])
    threshold = float(thresholds[np.argmax(recall - fpr)])
    assert 0 <= threshold <= 1
    scores = model.predict_proba(x[test])[:, 1]
    tn, fp, fn, tp = confusion_matrix(y[test], scores >= threshold).ravel()
    stats = dict(threshold=threshold, train=len(train), validation=len(val), test=len(test),
                 auc=float(roc_auc_score(y[test], scores)), false_positives=int(fp),
                 missed=int(fn), recall=float(tp/(tp+fn)), fpr=float(fp/(fp+tn)),
                 block_rate=float((tp+fp)/len(test)), features=FEATURES)
    print({k:v for k,v in stats.items() if k != 'features'})
    if not bootstrap and (OUT / "metrics.json").exists():
        publish(model, stats, x[val], y[val], x[test], y[test])
        return
    staging = OUT / f".bootstrap-{uuid4().hex}"
    staging.mkdir()
    model.save_model(str(staging / "model.cbm"))
    np.save(staging / "sessions.npy", x[test])
    np.save(staging / "labels.npy", y[test])
    (staging / "metrics.json").write_text(json.dumps(stats, indent=2))
    Detector(staging)
    (staging / "latest.txt").write_text("initial\n")
    for name in ("sessions.npy", "labels.npy", "model.cbm", "metrics.json", "latest.txt"):
        (staging / name).replace(OUT / name)
    staging.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ensure", action="store_true", help="Train only if no usable model exists")
    if parser.parse_args().ensure:
        ensure_model()
    else:
        main()
