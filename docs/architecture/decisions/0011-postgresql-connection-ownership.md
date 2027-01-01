# ADR-0011: Per-operation PostgreSQL Connections and Explicit Transaction Ownership

- Status: Accepted
- Date: 2027-01-01

## Context

FastAPI synchronous endpoints and analysis workers execute repository code across threads. The current container opens several long-lived connections, and `_PostgresConnectionAdapter` shares a mutable `_transaction_depth` between callers.

Psycopg connections are thread-safe, but cursors sharing a connection also share its transaction. Query execution on that connection is serialized, and a database error in one cursor can leave every cursor in an error state until rollback. Closing containers fixed the earlier connection leak, but it did not define transaction isolation between concurrent callers.

Cloud Run concurrency and worker heartbeats make connection count and transaction ownership deployment concerns, not only repository implementation details.

## Decision

Use a bounded `psycopg_pool.ConnectionPool` owned by the composition root and borrow a connection for one explicit unit of work.

1. Repository objects must not own a long-lived connection shared by concurrent callers.
2. Transaction boundaries must be explicit and connection-local. Nested behavior uses tested savepoints where required; a shared mutable depth counter is not an acceptable coordination mechanism.
3. Pool `min_size`, `max_size` and acquisition timeout are configuration, sized from deployment concurrency and server limits.
4. A session advisory lock remains on the same borrowed connection for its entire lifetime. Transaction-level advisory locks are preferred when they express the same invariant.
5. FastAPI lifespan, worker shutdown and heartbeat cleanup close their owned pools and stores.
6. Pool active/idle/wait/timeout metrics and concurrency tests are required operational evidence.

PgBouncer is deferred until its pooling mode is proven compatible with advisory locks, prepared statements and other session features. Increasing PostgreSQL `max_connections` is not a substitute for this ownership model.

## Consequences

### Positive

- Concurrent callers no longer share an implicit transaction or mutable transaction-depth state.
- Connection usage is bounded and observable instead of scaling with container construction.
- Rollback and lock behavior can be tested at the actual concurrency boundary.
- FastAPI and worker shutdown have explicit resource ownership.

### Negative

- Repository and unit-of-work call sites require a careful refactor.
- Connection acquisition adds queueing and a new timeout failure mode.
- Pool exhaustion can move saturation from PostgreSQL to the application pool unless metrics and alerts are provided.
- Some session-level features may prevent a later PgBouncer transaction-pooling migration.

## Rejected alternatives

- **Sharing one connection and adding only a lock**: serializes callers while retaining shared transaction fate and error propagation.
- **Increasing `max_connections`**: masks lifecycle and ownership defects rather than resolving them.
- **Immediate PgBouncer transaction pooling**: risks breaking session advisory locks and other connection-local behavior before compatibility is proven.
- **A new database or broker**: does not address the transaction-ownership defect.

## Implementation gate

T0 of the [Technical Roadmap](../../development/technical-roadmap.md) defines the refactor sequence and exit tests. Existing sources without `chunker_version` must retain their legacy chunk layout during this work; ADR-0010 remains unchanged.

References: [psycopg concurrent operations](https://www.psycopg.org/psycopg3/docs/advanced/async.html), [psycopg connection pools](https://www.psycopg.org/psycopg3/docs/advanced/pool.html), [PostgreSQL advisory locks](https://www.postgresql.org/docs/current/explicit-locking.html).
