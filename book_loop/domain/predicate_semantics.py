from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class PredicateKind(StrEnum):
    """Semantic role of a predicate for consistency checks."""

    UNKNOWN = "unknown"
    STATIC = "static"
    ATTRIBUTE = "attribute"
    LOCATION = "location"
    POSSESSION = "possession"
    STATUS = "status"
    RELATION = "relation"
    ACTION = "action"
    EVENT = "event"
    CAPABILITY = "capability"
    QUANTITY = "quantity"
    ROLE = "role"


class PredicateExclusivity(StrEnum):
    """How multiple values of a predicate should be interpreted."""

    UNKNOWN = "unknown"
    EXCLUSIVE = "exclusive"
    TEMPORAL = "temporal"
    MULTI_VALUED = "multi_valued"


@dataclass(frozen=True, slots=True)
class PredicateSemantics:
    """Deterministic metadata used by consistency rules."""

    kind: PredicateKind
    exclusivity: PredicateExclusivity
    supports_evolution: bool = False


class PredicateSemanticsRegistry:
    """Explicit predicate semantics with a configurable unknown-predicate policy."""

    _SEMANTICS: dict[str, PredicateSemantics] = {
        "age": PredicateSemantics(PredicateKind.QUANTITY, PredicateExclusivity.TEMPORAL, True),
        "lives_in": PredicateSemantics(PredicateKind.LOCATION, PredicateExclusivity.TEMPORAL, True),
        "located_in": PredicateSemantics(PredicateKind.LOCATION, PredicateExclusivity.TEMPORAL, True),
        "occupation": PredicateSemantics(PredicateKind.ROLE, PredicateExclusivity.TEMPORAL, True),
        "alive_status": PredicateSemantics(PredicateKind.STATUS, PredicateExclusivity.TEMPORAL, True),
        "owns": PredicateSemantics(PredicateKind.POSSESSION, PredicateExclusivity.MULTI_VALUED, True),
        "belongs_to": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.TEMPORAL, True),
        "parent_of": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
        "spouse_of": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.TEMPORAL, True),
        "created_by": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.EXCLUSIVE),
        "is": PredicateSemantics(PredicateKind.ATTRIBUTE, PredicateExclusivity.MULTI_VALUED),
    }

    def __init__(
        self,
        *,
        overrides: Mapping[str, PredicateSemantics] | None = None,
        include_defaults: bool = True,
        allow_unknown: bool = True,
    ) -> None:
        self._semantics = dict(self._SEMANTICS) if include_defaults else {}
        self._allow_unknown = allow_unknown
        for predicate, semantics in (overrides or {}).items():
            normalized = predicate.strip().casefold()
            if not normalized:
                raise ValueError("Predicate names must not be empty")
            self._semantics[normalized] = semantics

    def get(self, predicate: str) -> PredicateSemantics:
        return self._semantics.get(
            predicate.strip().casefold(),
            PredicateSemantics(PredicateKind.UNKNOWN, PredicateExclusivity.UNKNOWN),
        )

    def allows(self, predicate: str) -> bool:
        return self._allow_unknown or predicate.strip().casefold() in self._semantics

    @property
    def allow_unknown(self) -> bool:
        return self._allow_unknown

    def declared_predicates(self) -> tuple[str, ...]:
        return tuple(sorted(self._semantics))
