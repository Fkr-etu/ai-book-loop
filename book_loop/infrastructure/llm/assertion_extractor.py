from __future__ import annotations

import logging

from pydantic import BaseModel, Field

from book_loop.domain.domain_profile import BOOK_DOMAIN_PROFILE, DomainProfile
from book_loop.domain.models import DocumentChunk, ExtractedAssertion
from book_loop.domain.protocols import LLMProvider, PredicateNormalizer
from book_loop.infrastructure.nlp.predicate_normalizer import RuleBasedPredicateNormalizer

logger = logging.getLogger(__name__)


class ExtractedAssertionDraft(BaseModel):
    """Provider-facing assertion shape; source provenance is derived outside the LLM."""

    statement: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    predicate: str = Field(min_length=1)
    object: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)


class ExtractedAssertions(BaseModel):
    """Provider-facing wrapper because Gemini structured outputs are object-shaped."""

    assertions: list[ExtractedAssertionDraft]


class LLMAssertionExtractor:
    """LLM adapter that converts a chunk into structured, non-canonical assertions."""

    _BASE_PROMPT = (
        "Extract factual assertions from the supplied source chunk. "
        "Only extract facts explicitly supported by the text. "
        "For each assertion provide the exact statement, subject, predicate, object and confidence. "
        "The statement must be an exact contiguous excerpt from the supplied source chunk; "
        "do not paraphrase it. Do not infer facts that are not supported by the source. "
        "Prefer a small set of high-value assertions and keep statements concise. "
        "Return no more than 12 assertions. "
    )
    _NARRATIVE_PREDICATE_GUIDANCE = (
        "Use a concise semantic predicate such as age, lives_in, occupation, parent_of, "
        "spouse_of, located_in, created_by or belongs_to when applicable."
    )
    SYSTEM_PROMPT = _BASE_PROMPT + _NARRATIVE_PREDICATE_GUIDANCE

    def __init__(
        self,
        provider: LLMProvider,
        predicate_normalizer: PredicateNormalizer | None = None,
        *,
        language: str = "fr",
        domain_profile: DomainProfile | None = None,
    ) -> None:
        self._provider = provider
        self._predicate_normalizer = predicate_normalizer or RuleBasedPredicateNormalizer()
        self._language = language
        self._system_prompt = self._build_system_prompt(domain_profile)

    @classmethod
    def _build_system_prompt(cls, profile: DomainProfile | None) -> str:
        if profile is None or profile.key == BOOK_DOMAIN_PROFILE.key:
            return cls.SYSTEM_PROMPT
        semantics = profile.predicate_semantics
        predicates = semantics.declared_predicates()
        guidance = (
            f"This chunk belongs to a {profile.label} project ({profile.project_label}). "
            f"Extract {profile.claim_label} statements. "
        )
        if semantics.allow_unknown:
            if predicates:
                guidance += f"Prefer these declared predicates when applicable: {', '.join(predicates)}. "
            guidance += "If no declared predicate fits, use a concise snake_case predicate. "
        else:
            if predicates:
                guidance += f"Use only these declared predicates: {', '.join(predicates)}. "
            guidance += "If no declared predicate fits, do not extract that fact. "
        guidance += "Do not use narrative predicates such as age, lives_in or parent_of."
        return cls._BASE_PROMPT + guidance

    @staticmethod
    def _to_extracted_assertion(
        *,
        chunk_content: str,
        draft: ExtractedAssertionDraft,
        predicate_normalizer: PredicateNormalizer | None = None,
        language: str = "fr",
    ) -> ExtractedAssertion:
        """Build source provenance only when the statement has one unique source location."""
        positions: list[int] = []
        start = 0
        while True:
            index = chunk_content.find(draft.statement, start)
            if index < 0:
                break
            positions.append(index)
            start = index + 1

        if not positions:
            raise ValueError("Assertion extractor returned a statement not found in source chunk")
        if len(positions) > 1:
            raise ValueError("Assertion extractor returned an ambiguous statement found multiple times in source chunk")

        normalizer = predicate_normalizer or RuleBasedPredicateNormalizer()
        start = positions[0]
        return ExtractedAssertion(
            statement=draft.statement,
            subject=draft.subject,
            predicate=normalizer.normalize(predicate=draft.predicate, language=language),
            object=draft.object,
            confidence=draft.confidence,
            start_offset=start,
            end_offset=start + len(draft.statement),
        )

    def extract(self, *, chunk: DocumentChunk) -> list[ExtractedAssertion]:
        result = self._provider.generate_structured(
            system_prompt=self._system_prompt,
            user_prompt=f"SOURCE CHUNK:\n{chunk.content}",
            schema=ExtractedAssertions,
            thinking_level="minimal",
            max_output_tokens=4096,
        )
        assertions: list[ExtractedAssertion] = []
        for draft in result.assertions:
            try:
                assertions.append(
                    self._to_extracted_assertion(
                        chunk_content=chunk.content,
                        draft=draft,
                        predicate_normalizer=self._predicate_normalizer,
                        language=self._language,
                    )
                )
            except ValueError:
                logger.warning(
                    "Dropping ungrounded or ambiguous assertion from source chunk %s: %r",
                    chunk.id,
                    draft.statement,
                )
        return assertions
