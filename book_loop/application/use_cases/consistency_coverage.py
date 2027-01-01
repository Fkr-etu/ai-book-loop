from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from book_loop.domain.epistemic import AssertionEpistemicStore, should_defer_conflict
from book_loop.domain.models import Assertion
from book_loop.domain.predicate_semantics import (
    PredicateExclusivity,
    PredicateKind,
    PredicateSemanticsRegistry,
)
from book_loop.domain.temporal import AssertionTemporalContextStore, TemporalRelation


class Claim(Protocol):
    subject: str
    predicate: str
    object: str


class PairDisposition(StrEnum):
    SUBJECT_MISMATCH = "subject_mismatch"
    PREDICATE_MISMATCH = "predicate_mismatch"
    SAME_OBJECT = "same_object"
    ACTION_EVENT = "action_event"
    MULTI_VALUED = "multi_valued"
    TEMPORAL_MISSING_SCOPE = "temporal_missing_scope"
    TEMPORAL_NON_OVERLAPPING = "temporal_non_overlapping"
    EPISTEMIC_DEFERRED = "epistemic_deferred"
    CANDIDATE = "candidate"


@dataclass(frozen=True)
class ConflictCoverage:
    total_assertions: int
    total_pairs: int
    subject_mismatch: int
    same_subject_pairs: int
    predicate_mismatch: int
    same_predicate_pairs: int
    same_object: int
    different_object_pairs: int
    action_event_excluded: int
    multi_valued_excluded: int
    temporal_missing_scope: int
    temporal_non_overlapping: int
    temporal_overlapping: int
    epistemic_deferred: int
    final_candidates: int


def assertion_group_key(assertion: Claim) -> tuple[str, str]:
    return assertion.subject.strip().casefold(), assertion.predicate.strip().casefold()


def candidate_pair_indices(assertions: Sequence[Claim]) -> list[tuple[int, int]]:
    groups: dict[tuple[str, str], list[int]] = {}
    for index, assertion in enumerate(assertions):
        groups.setdefault(assertion_group_key(assertion), []).append(index)
    pairs = [
        (group[left_index], group[right_index])
        for group in groups.values()
        for left_index in range(len(group))
        for right_index in range(left_index + 1, len(group))
    ]
    pairs.sort()
    return pairs


def classify_pair(
    left: Claim,
    right: Claim,
    *,
    temporal_context_store: AssertionTemporalContextStore | None,
    predicate_semantics: PredicateSemanticsRegistry,
    epistemic_store: AssertionEpistemicStore | None = None,
) -> PairDisposition:
    left_id = getattr(left, "id", None)
    right_id = getattr(right, "id", None)
    if left_id is not None and left_id == right_id:
        return PairDisposition.SUBJECT_MISMATCH
    left_group = assertion_group_key(left)
    right_group = assertion_group_key(right)
    if left_group[0] != right_group[0]:
        return PairDisposition.SUBJECT_MISMATCH
    if left_group[1] != right_group[1]:
        return PairDisposition.PREDICATE_MISMATCH
    if not predicate_semantics.allows(left.predicate):
        return PairDisposition.PREDICATE_MISMATCH
    if left.object.strip().casefold() == right.object.strip().casefold():
        return PairDisposition.SAME_OBJECT

    semantics = predicate_semantics.get(left.predicate)
    if semantics.kind in {PredicateKind.ACTION, PredicateKind.EVENT}:
        return PairDisposition.ACTION_EVENT
    if semantics.exclusivity is PredicateExclusivity.MULTI_VALUED:
        return PairDisposition.MULTI_VALUED

    if temporal_context_store is None:
        temporal_scope_missing = False
    else:
        left_scope = temporal_context_store.get_temporal_scope(assertion_id=left.id)
        right_scope = temporal_context_store.get_temporal_scope(assertion_id=right.id)
        temporal_scope_missing = left_scope is None or right_scope is None
        if not temporal_scope_missing:
            # The finer temporal model is the source of truth for ordered scopes.
            # Only BEFORE/AFTER are ineligible; all other ordered relations remain
            # eligible for the semantic conflict detector.
            relation = left_scope.relation_to(right_scope)
            if relation in {TemporalRelation.BEFORE, TemporalRelation.AFTER}:
                return PairDisposition.TEMPORAL_NON_OVERLAPPING

    if temporal_scope_missing:
        if epistemic_store is not None:
            left_epistemic = epistemic_store.get_epistemic(assertion_id=left.id)
            right_epistemic = epistemic_store.get_epistemic(assertion_id=right.id)
            if left_epistemic is not None and right_epistemic is not None:
                if should_defer_conflict(left_epistemic, right_epistemic):
                    return PairDisposition.EPISTEMIC_DEFERRED
        return PairDisposition.TEMPORAL_MISSING_SCOPE

    if epistemic_store is not None:
        left_epistemic = epistemic_store.get_epistemic(assertion_id=left.id)
        right_epistemic = epistemic_store.get_epistemic(assertion_id=right.id)
        if left_epistemic is not None and right_epistemic is not None:
            if should_defer_conflict(left_epistemic, right_epistemic):
                return PairDisposition.EPISTEMIC_DEFERRED

    return PairDisposition.CANDIDATE


def measure_coverage(
    assertions: list[Assertion],
    *,
    temporal_context_store: AssertionTemporalContextStore | None,
    predicate_semantics: PredicateSemanticsRegistry | None = None,
    epistemic_store: AssertionEpistemicStore | None = None,
) -> ConflictCoverage:
    registry = predicate_semantics or PredicateSemanticsRegistry()
    counts = {disposition: 0 for disposition in PairDisposition}
    total_pairs = 0

    for index, left in enumerate(assertions):
        for right in assertions[index + 1 :]:
            total_pairs += 1
            counts[
                classify_pair(
                    left,
                    right,
                    temporal_context_store=temporal_context_store,
                    predicate_semantics=registry,
                    epistemic_store=epistemic_store,
                )
            ] += 1

    same_subject = total_pairs - counts[PairDisposition.SUBJECT_MISMATCH]
    same_predicate = same_subject - counts[PairDisposition.PREDICATE_MISMATCH]
    different_object = same_predicate - counts[PairDisposition.SAME_OBJECT]

    return ConflictCoverage(
        total_assertions=len(assertions),
        total_pairs=total_pairs,
        subject_mismatch=counts[PairDisposition.SUBJECT_MISMATCH],
        same_subject_pairs=same_subject,
        predicate_mismatch=counts[PairDisposition.PREDICATE_MISMATCH],
        same_predicate_pairs=same_predicate,
        same_object=counts[PairDisposition.SAME_OBJECT],
        different_object_pairs=different_object,
        action_event_excluded=counts[PairDisposition.ACTION_EVENT],
        multi_valued_excluded=counts[PairDisposition.MULTI_VALUED],
        temporal_missing_scope=counts[PairDisposition.TEMPORAL_MISSING_SCOPE],
        temporal_non_overlapping=counts[PairDisposition.TEMPORAL_NON_OVERLAPPING],
        temporal_overlapping=counts[PairDisposition.CANDIDATE],
        epistemic_deferred=counts[PairDisposition.EPISTEMIC_DEFERRED],
        final_candidates=counts[PairDisposition.CANDIDATE],
    )
