# VPN session review

[One-page project overview (PDF)](output/pdf/one-pager.pdf) · [Editable source](output/pdf/one_pager.py)

## Business value

A network operator with a no-VPN policy can replay labeled connections, estimate how often the policy misses VPN traffic and measure how many legitimate sessions would be disrupted. Each decision applies to one recorded flow. The demo never captures packets or changes routing.

## Run locally

After cloning, install uv, Python 3.12 and Docker Compose v2 or later. Run the dataset script from the repository root **before the first Compose startup**. It uses only the Python standard library.

```sh
cp .env.example .env
uv run --no-project --python 3.12 download_datasets.py
docker compose up
```

The script downloads both b=2 Parquet files from [SFR-M v1, Marcelo Fernandes](https://data.mendeley.com/datasets/wc48j3hn7w/1) into `datasets/` (2.62 GB total). It verifies SHA-256, skips valid files and stops on a checksum mismatch without overwriting an existing file. Training uses the embeddings only. The token file is included for reproducibility.

If automatic download fails, place the following files in `datasets/` manually and rerun the script to verify them.

- `SFR-M_embeddings_iscx-vpn-nonvpn_nB-64_b-2_M-4.parquet`
- `SFR-M_flow-tokens_iscx-vpn-nonvpn_nB-64_b-2_M-4.parquet`

No pretrained weights are required. On startup, Compose runs `uv sync --frozen --no-build` followed by `uv run --no-sync python train.py --ensure`. This loads the current model, checks the replay files and performs a trial prediction. If weights are missing, damaged or referenced by a broken version pointer, setup trains the default CatBoost model on the local embeddings and activates it as `initial`. A valid model is reused. The API and worker start only after setup and tests pass.

After initial setup, use `docker compose up` directly. Follow progress with `docker compose logs -f setup`. Dependencies and service state live under `runtime/`, model and replay arrays under `artifacts/`. Keep the entire bundle together. Use `docker compose down` to stop the demo. PostgreSQL trusts clients on the private Compose network. Use only on a trusted local machine.

## Configuration

Copy `.env.example` only once. Edit `.env` in the project root, then run `docker compose up -d` to apply changes. Compose uses each published port both inside the container and on the host. Only the three loopback addresses below are published. The links show defaults.

| Setting | Controls |
|---|---|
| `API_PORT`, `UI_PORT`, `GRAFANA_PORT` | Browser URLs, UI links and smoke checks |
| `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER` | Database, health checks, ETL and dashboard connection |
| `KAFKA_PORT`, `KAFKA_CONTROLLER_PORT`, `KAFKA_TOPIC`, `KAFKA_GROUP` | Broker, controller and replay stream |
| `PROMETHEUS_PORT`, `WORKER_METRICS_PORT`, `SCRAPE_INTERVAL` | Private metrics endpoints and scrape frequency |
| `AIRFLOW_HEALTH_PORT`, `AIRFLOW_LOG_PORT`, `QUALITY_CRON` | Scheduler health, task logs and ETL schedule |
| `REPLAY_MEAN_SECONDS` | Default mean interval in the Streamlit replay controls |
| `MODEL_*`, `EARLY_STOPPING_ROUNDS` | Next training run, including manual retraining |

Use distinct published ports and separate Kafka listener ports. Set database and user names before initializing PostgreSQL. Changing these variables does not rename existing databases or roles. Keep the limits, timeouts and refresh intervals positive.

## Demo

1. Open [Streamlit](http://localhost:8501), set **Batch size** and **Mean interval (seconds)**, then click **Replay sample**. Try 120 sessions at 1 second each and watch **Replay progress** in Grafana. The chart counts all decisions within its rolling five-minute window. The UI submits one request immediately, then samples normal intervals with a standard deviation of 10% of the mean. Slow API calls can extend the interval. Zero disables the wait. **Stop replay** cancels future requests. The API's batch endpoint remains immediate. Filter recent decisions or inspect one held-out row by index.
2. Inspect [Swagger](http://localhost:8000/docs). POST /predict?index=0 returns a request ID. Poll GET /predictions/{id} for the score and decision.
3. Open [Grafana](http://localhost:3000) to inspect replay decisions. Follow the **Inference performance** link at the top to check the worker. Allow one five-minute Airflow cycle after replay for the hourly charts.
4. Run `uv run --no-project --env-file .env --python 3.12 smoke.py` from the project root to submit up to 50 more sessions and validate persisted results.

## Python environment

The application uses Python 3.12. Declare dependencies in `pyproject.toml` and commit `uv.lock` after updating them with `uv add` or `uv remove`. For local development:

```sh
uv sync --locked
uv run --locked --env-file .env python -m unittest
```

Compose shares a separate Linux environment under `runtime/uv/venv` across the API, worker and UI. The Airflow scheduler uses its upstream image and launches training with the same uv-managed interpreter as the worker. The download and smoke scripts use only the standard library so they run without installing the ML stack on the host.

## Verification and monitoring

Run `docker compose exec worker uv run --no-sync python -m unittest` to repeat the tests. The worker logs each persisted decision, request ID, model version, score and threshold to `artifacts/decisions.log` with three rotated backups. Use `docker compose logs -f worker` to follow live traffic.

### Grafana dashboards

- [VPN gateway](http://localhost:3000/d/gateway/vpn-gateway) compares decisions with recorded labels over the selected time range. The score histogram groups sessions into bins of width 0.1. **Near threshold** counts scores within 0.05 of the threshold in effect for each decision. The table separates model versions and thresholds.
- [Inference performance](http://localhost:3000/d/vpn-worker/inference-performance) shows worker availability, throughput by decision, latency percentiles, a latency heatmap, CPU and resident memory. Replay several batches while watching this dashboard. Latency covers scoring only. Percentiles are histogram estimates. The latency cards retain the last measured values during idle periods.

The overview reads decisions directly from PostgreSQL. The two hourly panels read the Airflow materialized view and can lag behind the totals. Recall is the fraction of VPN sessions blocked. False positive rate is the fraction of ordinary sessions blocked. Rates are undefined when the corresponding class is absent.

## Architecture

```mermaid
flowchart LR
    Dataset --> Training --> CatBoost
    Streamlit --> FastAPI --> Kafka --> Worker
    CatBoost --> Worker
    Worker --> PostgreSQL --> FastAPI
    Airflow -->|Refresh hourly view| PostgreSQL
    Worker --> Prometheus --> Grafana
    PostgreSQL --> Grafana
```

The API queues session references. The worker scores the recorded embedding, attaches the reference label for evaluation after inference and commits its Kafka offset after the database transaction. A unique request ID prevents duplicate rows on redelivery. Airflow refreshes a materialized view every five minutes. Replay metrics reflect the selected sessions and count repeated checks.

## Model and limitations

Training samples 8% of each capture with seed 42, removes duplicate feature vectors and splits by PCAP with five stratified group folds (three training, one validation, one test). Only the first 128 embedding coordinates enter CatBoost. Filename, application and VPN metadata are excluded. Validation selects the threshold maximizing recall minus false positive rate. Scores at or above the threshold produce BLOCK.

Local run on 60,296 training, 19,048 validation and 19,049 test records:

| Threshold | ROC AUC | Recall | False positive rate | False blocks | Missed VPN |
|---|---|---|---|---|---|
| 0.11892 | 0.8435 | 92.76% | 34.35% | 5,182 | 287 |

The high false positive rate makes automatic enforcement unsuitable for production. These exploratory figures depend on the capture split. Earlier tuning used a different split of the same corpus. A prospective evaluation on new networks is required before deployment.

The Dockerfile is an optional standalone image recipe for the Python services. Compose uses the same base image with a project-local dependency cache to avoid external build caches.

## Hot model updates

Trigger the manual Airflow DAG while the stack is running:

```sh
docker compose exec airflow airflow dags trigger retrain_catboost
```

Replay traffic in Streamlit during training. Check the sidebar or GET /model for the published version. The worker checks the pointer before each session. GET /predictions records the actual version and threshold used for each decision. Rows created before version tracking retain a null threshold.

The DAG reuses the local dataset and the fixed PCAP split. With unchanged inputs, deterministic retraining can produce identical predictions. Candidates remain under `artifacts/versions/`. The publisher compares both models on the same validation rows and atomically replaces `artifacts/latest.txt` only if ROC AUC does not decrease and the replay set is unchanged. An unreadable candidate leaves the running detector in memory. Retraining is manual because this demo has no incoming training data.
