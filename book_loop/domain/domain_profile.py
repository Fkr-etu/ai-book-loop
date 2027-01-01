from __future__ import annotations

from dataclasses import dataclass

from book_loop.domain.predicate_semantics import (
    PredicateExclusivity,
    PredicateKind,
    PredicateSemantics,
    PredicateSemanticsRegistry,
)


@dataclass(frozen=True, slots=True)
class DomainProfile:
    key: str
    label: str
    project_label: str
    claim_label: str
    canon_meaning: str
    conflict_meaning: str
    reviewer_label: str
    predicate_semantics: PredicateSemanticsRegistry

    def __post_init__(self) -> None:
        if not self.key or self.key != self.key.strip().casefold():
            raise ValueError("Domain profile keys must be non-empty and normalized")
        for field_name in (
            "label",
            "project_label",
            "claim_label",
            "canon_meaning",
            "conflict_meaning",
            "reviewer_label",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"Domain profile {field_name} must not be empty")


BOOK_DOMAIN_PROFILE = DomainProfile(
    key="book",
    label="Book",
    project_label="Book",
    claim_label="Narrative assertion",
    canon_meaning="Approved narrative fact for this book",
    conflict_meaning="Potential continuity contradiction",
    reviewer_label="Author",
    predicate_semantics=PredicateSemanticsRegistry(),
)

ACADEMIC_THESIS_DOMAIN_PROFILE = DomainProfile(
    key="academic-thesis",
    label="Academic thesis",
    project_label="Thesis corpus",
    claim_label="Academic claim",
    canon_meaning="Claim approved for this thesis project, not scientific truth",
    conflict_meaning="Potential incompatibility requiring academic review",
    reviewer_label="Researcher",
    predicate_semantics=PredicateSemanticsRegistry(
        include_defaults=False,
        allow_unknown=False,
        overrides={
            "supports": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "contradicts": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "reports": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "recommends": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "supersedes": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "has_population": PredicateSemantics(PredicateKind.ATTRIBUTE, PredicateExclusivity.MULTI_VALUED),
            "has_outcome": PredicateSemantics(PredicateKind.ATTRIBUTE, PredicateExclusivity.MULTI_VALUED),
            "has_study_design": PredicateSemantics(PredicateKind.ATTRIBUTE, PredicateExclusivity.MULTI_VALUED),
            "has_doi": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
            "has_pmid": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
            "published_on": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
        },
    ),
)

TECHNICAL_DOCUMENTATION_DOMAIN_PROFILE = DomainProfile(
    key="technical-documentation",
    label="Technical documentation",
    project_label="Documentation corpus",
    claim_label="Documentation assertion",
    canon_meaning="Rule approved for this documentation corpus",
    conflict_meaning="Potential stale or contradictory rule",
    reviewer_label="Documentation owner",
    predicate_semantics=PredicateSemanticsRegistry(
        include_defaults=False,
        allow_unknown=False,
        overrides={
            "defines": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "requires": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "depends_on": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "deprecates": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "supersedes": PredicateSemantics(PredicateKind.RELATION, PredicateExclusivity.MULTI_VALUED),
            "has_version": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
            "effective_from": PredicateSemantics(PredicateKind.STATIC, PredicateExclusivity.EXCLUSIVE),
        },
    ),
)
