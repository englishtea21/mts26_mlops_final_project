from datetime import datetime, timezone

from airflow import DAG
from airflow.operators.bash import BashOperator


with DAG("retrain_catboost", schedule=None, catchup=False, max_active_runs=1,
         start_date=datetime(2025, 1, 1, tzinfo=timezone.utc)) as dag:
    BashOperator(
        task_id="train_and_publish",
        cwd="/app",
        bash_command="python -S train.py",
        append_env=True,
        env={"PYTHONPATH": "/runtime/packages", "MPLCONFIGDIR": "/tmp/matplotlib"},
    )
