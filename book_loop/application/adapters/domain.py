from __future__ import annotations

from collections.abc import Sequence

from book_loop.application.ports.domain_adapter import DomainAdapter, DomainAdapterRegistry
from book_loop.application.use_cases.character_continuity_detector import CharacterContinuityDetector
from book_loop.application.use_cases.causal_relation_consistency_detector import CausalRelationConsistencyDetector
from book_loop.application.use_cases.inverse_relation_consistency_detector import InverseRelationConsistencyDetector
from book_loop.application.use_cases.temporal_relation_consistency_detector import TemporalRelationConsistencyDetector
from book_loop.application.use_cases.timeline_consistency_detector import TimelineConsistencyDetector
from book_loop.application.use_cases.boolean_contradiction_consistency_detector import BooleanContradictionConsistencyDetector
from book_loop.application.use_cases.world_continuity_detector import WorldContinuityDetector
from book_loop.domain.consistency import ConsistencyDetector
from book_loop.domain.domain_profile import (
    ACADEMIC_THESIS_DOMAIN_PROFILE,
    BOOK_DOMAIN_PROFILE,
    TECHNICAL_DOCUMENTATION_DOMAIN_PROFILE,
    DomainProfile,
)
from book_loop.domain.protocols import KnowledgeRepository
from book_loop.domain.temporal import AssertionTemporalContextStore


class CoreDomainAdapter:
    def __init__(self, profile: DomainProfile) -> None:
        self._profile = profile

    @property
    def profile(self) -> DomainProfile:
        return self._profile

    @property
    def uses_temporal_context(self) -> bool:
        return False

    def build_detectors(
        self,
        *,
        repository: KnowledgeRepository,
        temporal_context_store: AssertionTemporalContextStore | None,
        assertion_detector: ConsistencyDetector,
    ) -> Sequence[ConsistencyDetector]:
        return (assertion_detector,)


class BookDomainAdapter(CoreDomainAdapter):
    def __init__(self) -> None:
        super().__init__(BOOK_DOMAIN_PROFILE)

    @property
    def uses_temporal_context(self) -> bool:
        return True

    def build_detectors(
        self,
        *,
        repository: KnowledgeRepository,
        temporal_context_store: AssertionTemporalContextStore | None,
        assertion_detector: ConsistencyDetector,
    ) -> Sequence[ConsistencyDetector]:
        return (
            assertion_detector,
            TimelineConsistencyDetector(repository),
            TemporalRelationConsistencyDetector(repository),
            InverseRelationConsistencyDetector(repository),
            BooleanContradictionConsistencyDetector(repository),
            CausalRelationConsistencyDetector(repository),
            CharacterContinuityDetector(repository),
            WorldContinuityDetector(repository),
        )


class AcademicThesisDomainAdapter(CoreDomainAdapter):
    def __init__(self) -> None:
        super().__init__(ACADEMIC_THESIS_DOMAIN_PROFILE)


class TechnicalDocumentationDomainAdapter(CoreDomainAdapter):
    def __init__(self) -> None:
        super().__init__(TECHNICAL_DOCUMENTATION_DOMAIN_PROFILE)


def create_default_domain_adapter_registry() -> DomainAdapterRegistry:
    adapters: tuple[DomainAdapter, ...] = (
        BookDomainAdapter(),
        AcademicThesisDomainAdapter(),
        TechnicalDocumentationDomainAdapter(),
    )
    return DomainAdapterRegistry(adapters)
