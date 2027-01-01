from __future__ import annotations

from book_loop.domain.predicate_semantics import (
    PredicateExclusivity,
    PredicateKind,
    PredicateSemantics,
    PredicateSemanticsRegistry,
)


def test_registry_classifies_dynamic_location() -> None:
    semantics = PredicateSemanticsRegistry().get("located_in")

    assert semantics.kind is PredicateKind.LOCATION
    assert semantics.exclusivity is PredicateExclusivity.TEMPORAL
    assert semantics.supports_evolution is True


def test_registry_classifies_possession_as_multi_valued() -> None:
    semantics = PredicateSemanticsRegistry().get("owns")

    assert semantics.kind is PredicateKind.POSSESSION
    assert semantics.exclusivity is PredicateExclusivity.MULTI_VALUED
    assert semantics.supports_evolution is True


def test_unknown_predicates_are_conservative() -> None:
    semantics = PredicateSemanticsRegistry().get("predicate_not_yet_registered")

    assert semantics.kind is PredicateKind.UNKNOWN
    assert semantics.exclusivity is PredicateExclusivity.UNKNOWN
    assert semantics.supports_evolution is False


def test_registry_overrides_are_normalized_and_isolated() -> None:
    custom = PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED)
    registry = PredicateSemanticsRegistry(overrides={" Custom_Predicate ": custom})

    assert registry.get("custom_predicate") is custom
    assert registry.allows("CUSTOM_PREDICATE") is True
    assert PredicateSemanticsRegistry().get("custom_predicate").kind is PredicateKind.UNKNOWN


def test_restricted_registry_rejects_undeclared_predicates() -> None:
    custom = PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE)
    registry = PredicateSemanticsRegistry(
        include_defaults=False,
        allow_unknown=False,
        overrides={"has_doi": custom},
    )

    assert registry.allows("has_doi") is True
    assert registry.allows("alive_status") is False
    assert registry.get("alive_status").kind is PredicateKind.UNKNOWN
