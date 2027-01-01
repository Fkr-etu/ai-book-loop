from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol

from book_loop.domain.consistency import ConsistencyDetector
from book_loop.domain.domain_profile import DomainProfile
from book_loop.domain.protocols import KnowledgeRepository
from book_loop.domain.temporal import AssertionTemporalContextStore


class DomainAdapter(Protocol):
    @property
    def profile(self) -> DomainProfile: ...

    @property
    def uses_temporal_context(self) -> bool: ...

    def build_detectors(
        self,
        *,
        repository: KnowledgeRepository,
        temporal_context_store: AssertionTemporalContextStore | None,
        assertion_detector: ConsistencyDetector,
    ) -> Sequence[ConsistencyDetector]: ...


class DomainAdapterRegistry:
    def __init__(self, adapters: Iterable[DomainAdapter] = ()) -> None:
        self._adapters: dict[str, DomainAdapter] = {}
        for adapter in adapters:
            self.register(adapter)

    def register(self, adapter: DomainAdapter) -> None:
        key = adapter.profile.key
        if key in self._adapters:
            raise ValueError(f"Domain adapter already registered: {key}")
        self._adapters[key] = adapter

    def get(self, key: str) -> DomainAdapter:
        normalized = key.strip().casefold()
        try:
            return self._adapters[normalized]
        except KeyError:
            raise KeyError(f"Unknown domain adapter: {key}") from None

    def keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))
