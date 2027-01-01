from __future__ import annotations

import threading
from types import SimpleNamespace

import book_loop.worker as worker_module
from book_loop.worker import AnalysisWorker


def test_worker_run_closes_container_on_shutdown(monkeypatch) -> None:
    worker = object.__new__(AnalysisWorker)
    worker.worker_id = "worker-test"
    worker.lease_seconds = 900
    worker.poll_seconds = 0
    worker._stop = threading.Event()
    worker.health_server = None

    class FakeContainer:
        def __init__(self) -> None:
            self.close_calls = 0

        def close(self) -> None:
            self.close_calls += 1

    class FakeStore:
        def claim_next(self, **_kwargs):
            worker._stop.set()
            return None

    container = FakeContainer()
    worker.container = container
    worker.store = FakeStore()
    monkeypatch.setattr(worker_module.signal, "signal", lambda *_args: None)
    monkeypatch.setattr(worker, "_start_health_server", lambda: None)

    worker.run()

    assert container.close_calls == 1


def test_heartbeat_loop_closes_store_after_an_error(monkeypatch) -> None:
    worker = object.__new__(AnalysisWorker)
    worker.worker_id = "worker-test"
    worker.lease_seconds = 3
    worker.container = SimpleNamespace(pool=object())

    class FakeStop:
        def __init__(self) -> None:
            self.wait_calls = 0

        def wait(self, _interval: float) -> bool:
            self.wait_calls += 1
            return self.wait_calls > 1

    class FakeHeartbeatStore:
        instances = []

        def __init__(self, _pool) -> None:
            self.closed = False
            self.__class__.instances.append(self)

        def heartbeat(self, **_kwargs) -> None:
            raise RuntimeError("boom")

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(worker_module, "PostgresAnalysisJobStore", FakeHeartbeatStore)

    worker._heartbeat_loop("job-1", FakeStop())

    assert len(FakeHeartbeatStore.instances) == 1
    assert FakeHeartbeatStore.instances[0].closed is True
