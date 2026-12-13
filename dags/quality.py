from os import environ as env
from datetime import datetime, timezone
from contextlib import closing

import psycopg2
from airflow.decorators import dag, task


@dag(schedule=env["QUALITY_CRON"], start_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
     catchup=False, max_active_runs=1)
def session_quality():
    @task(retries=2)
    def refresh():
        with closing(psycopg2.connect("")) as db, db, db.cursor() as cur:
            cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY hourly")

    refresh()


session_quality()
