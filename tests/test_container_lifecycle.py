from book_loop.infrastructure.container import Container


class ClosableResource:
    def __init__(self) -> None:
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1


def test_container_close_closes_every_postgres_resource_once() -> None:
    container = object.__new__(Container)
    container._closed = False
    resources = [ClosableResource() for _ in range(6)]
    container.pool = ClosableResource()
    (
        container.repository,
        container.billing_repository,
        container.auth_rate_limiter,
        container.workflow_store,
        container.analysis_job_store,
        container.observability,
    ) = resources

    container.close()
    container.close()

    assert [resource.close_calls for resource in resources] == [1, 1, 1, 1, 1, 1]
    assert container.pool.close_calls == 1
