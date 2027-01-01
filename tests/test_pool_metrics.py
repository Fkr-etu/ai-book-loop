from __future__ import annotations

import json
import logging

from book_loop.infrastructure.database.postgres import PoolMetrics


class FakePool:
    def get_stats(self) -> dict[str, int]:
        return {
            "pool_min": 1,
            "pool_max": 10,
            "pool_size": 5,
            "pool_available": 2,
            "requests_waiting": 3,
            "requests_num": 20,
            "requests_queued": 4,
            "requests_wait_ms": 125,
            "requests_errors": 2,
        }


def test_pool_metrics_snapshot_derives_active_and_idle_connections() -> None:
    metrics = PoolMetrics(FakePool())

    assert metrics.snapshot() == {
        "pool_min_size": 1,
        "pool_max_size": 10,
        "pool_size": 5,
        "active_connections": 3,
        "idle_connections": 2,
        "waiting_requests": 3,
        "requests_total": 20,
        "queued_requests_total": 4,
        "wait_time_ms_total": 125,
        "request_errors_total": 2,
        "timeouts_total": 0,
    }


def test_pool_metrics_export_is_structured_and_interval_bounded(caplog) -> None:
    metrics = PoolMetrics(FakePool(), interval_seconds=3600)

    with caplog.at_level(logging.INFO, logger="book_loop.database.pool"):
        first = metrics.export(force=True)
        second = metrics.export()

    events = [
        json.loads(record.msg)
        for record in caplog.records
        if record.name == "book_loop.database.pool" and record.msg.startswith("{")
    ]
    assert first == second
    assert len(events) == 1
    assert events[0]["event"] == "postgres_pool_metrics"
    assert events[0]["active_connections"] == 3
    assert events[0]["idle_connections"] == 2
    assert events[0]["waiting_requests"] == 3
    assert events[0]["wait_time_ms_total"] == 125


def test_pool_metrics_timeout_is_counted_and_exported_immediately(caplog) -> None:
    metrics = PoolMetrics(FakePool(), interval_seconds=3600)

    with caplog.at_level(logging.INFO, logger="book_loop.database.pool"):
        metrics.record_timeout()

    assert metrics.snapshot()["timeouts_total"] == 1
    event = next(
        json.loads(record.msg)
        for record in caplog.records
        if record.name == "book_loop.database.pool" and record.msg.startswith("{")
    )
    assert event["event"] == "postgres_pool_timeout"
    assert event["timeouts_total"] == 1
