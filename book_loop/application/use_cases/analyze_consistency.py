from __future__ import annotations

from typing import cast

from book_loop.application.adapters.domain import BookDomainAdapter
from book_loop.application.ports.domain_adapter import DomainAdapter
from book_loop.application.use_cases.assertion_consistency_detector import AssertionConsistencyDetector
from book_loop.application.use_cases.consistency_engine import UnifiedConsistencyEngine
from book_loop.domain.consistency import ConsistencyIssue
from book_loop.domain.protocols import KnowledgeRepository
from book_loop.domain.temporal import AssertionTemporalContextStore


class AnalyzeConsistency:
    """Build an evidence-backed consistency report through the unified engine."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        *,
        temporal_context_store: AssertionTemporalContextStore | None = None,
        domain_adapter: DomainAdapter | None = None,
    ) -> None:
        self.repository = repository
        self.domain_adapter = domain_adapter or BookDomainAdapter()
        profile = self.domain_adapter.profile
        temporal_store = temporal_context_store if self.domain_adapter.uses_temporal_context else None
        self._assertion_detector = AssertionConsistencyDetector(
            repository,
            temporal_context_store=temporal_store,
            predicate_semantics=profile.predicate_semantics,
        )
        detectors = self.domain_adapter.build_detectors(
            repository=repository,
            temporal_context_store=temporal_store,
            assertion_detector=self._assertion_detector,
        )
        self._engine = UnifiedConsistencyEngine(detectors)

    def execute(self, *, book_id: str) -> list[ConsistencyIssue]:
        return cast(list[ConsistencyIssue], self._engine.detect(book_id=book_id))

    def list_existing(self, *, book_id: str) -> list[ConsistencyIssue]:
        """Preserve the existing read-only API while using the assertion projection."""
        return self._assertion_detector.list_existing(book_id=book_id)
