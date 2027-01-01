from __future__ import annotations

import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import dict_row

from book_loop.infrastructure.config import Settings
from book_loop.infrastructure.database.postgres import (
    PostgresBookRepository,
    _normalize_postgres_url,
    create_pool,
)


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL integration tests")


def _configured_concurrency(step_id: str) -> int:
    cloudbuild = (Path(__file__).parents[1] / "cloudbuild.yaml").read_text()
    marker = f"- id: {step_id}"
    assert marker in cloudbuild
    step = cloudbuild.split(marker, 1)[1].split("\n  - id:", 1)[0]
    match = re.search(r"--concurrency=(\d+)", step)
    assert match is not None
    return int(match.group(1))


def test_pool_stays_within_limits_at_configured_cloud_run_concurrency() -> None:
    """Exercise API, worker and heartbeat demand at the deployment boundary."""
    api_concurrency = _configured_concurrency("deploy-api")
    worker_concurrency = _configured_concurrency("deploy-analysis-worker")
    heartbeat_connections = 1
    connection_demand = api_concurrency + worker_concurrency + heartbeat_connections
    settings = Settings(
        database_url=DATABASE_URL,
        app_environment="test",
        auth_secret_key="test-secret",
        database_pool_timeout_seconds=5,
    )
    database_url = _normalize_postgres_url(DATABASE_URL)
    with psycopg.connect(database_url, row_factory=dict_row, autocommit=True) as connection:
        server_max_connections = int(connection.execute("SHOW max_connections").fetchone()["max_connections"])

    assert connection_demand <= settings.database_pool_max_size
    assert settings.database_pool_max_size < server_max_connections

    pool = create_pool(
        DATABASE_URL,
        min_size=settings.database_pool_min_size,
        max_size=settings.database_pool_max_size,
        timeout=settings.database_pool_timeout_seconds,
        metrics_interval_seconds=3600,
    )
    try:
        repository = PostgresBookRepository(pool)
        barrier = threading.Barrier(connection_demand + 1)

        def borrow_and_query() -> None:
            with repository.transaction():
                repository._connection.execute("SELECT 1").fetchone()
                barrier.wait(timeout=15)
                barrier.wait(timeout=15)
                for _ in range(10):
                    repository._connection.execute("SELECT 1").fetchone()

        with ThreadPoolExecutor(max_workers=connection_demand) as executor:
            futures = [executor.submit(borrow_and_query) for _ in range(connection_demand)]
            barrier.wait(timeout=15)
            with psycopg.connect(database_url, row_factory=dict_row, autocommit=True) as observer:
                during_load = pool.metrics.snapshot()
                server_connections = int(observer.execute(
                    "SELECT COUNT(*) AS count FROM pg_stat_activity WHERE datname = current_database()"
                ).fetchone()["count"])
            barrier.wait(timeout=15)
            for future in futures:
                future.result(timeout=15)

        after_load = pool.metrics.snapshot()
        assert during_load["active_connections"] == connection_demand
        assert during_load["pool_size"] <= settings.database_pool_max_size
        assert during_load["pool_size"] < server_max_connections
        assert during_load["waiting_requests"] == 0
        assert during_load["timeouts_total"] == 0
        assert server_connections < server_max_connections
        assert after_load["pool_size"] <= settings.database_pool_max_size
        assert after_load["timeouts_total"] == 0
    finally:
        pool.close()
