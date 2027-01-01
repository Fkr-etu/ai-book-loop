from __future__ import annotations

import pytest

from book_loop.domain.llm_errors import (
    LLMFailureCategory,
    LLMProviderError,
    LLMSchemaError,
    llm_failure_category_for_http_status,
)


@pytest.mark.parametrize(
    ("status_code", "category", "retryable"),
    [
        (408, LLMFailureCategory.TRANSPORT, True),
        (429, LLMFailureCategory.RATE_LIMIT, True),
        (500, LLMFailureCategory.SERVER, True),
        (503, LLMFailureCategory.SERVER, True),
        (400, LLMFailureCategory.BUSINESS, False),
        (401, LLMFailureCategory.BUSINESS, False),
        (422, LLMFailureCategory.BUSINESS, False),
    ],
)
def test_http_status_classification(
    status_code: int,
    category: LLMFailureCategory,
    retryable: bool,
) -> None:
    error = LLMProviderError(
        "provider response",
        category=llm_failure_category_for_http_status(status_code),
    )

    assert error.category is category
    assert error.retryable is retryable


@pytest.mark.parametrize(
    "category",
    [
        LLMFailureCategory.SCHEMA,
        LLMFailureCategory.CONTENT,
        LLMFailureCategory.BUSINESS,
        LLMFailureCategory.UNKNOWN,
    ],
)
def test_non_retryable_categories(category: LLMFailureCategory) -> None:
    assert LLMProviderError("failure", category=category).retryable is False


def test_schema_error_preserves_the_existing_value_error_contract() -> None:
    error = LLMSchemaError("invalid schema", category=LLMFailureCategory.SCHEMA)

    assert isinstance(error, LLMProviderError)
    assert isinstance(error, ValueError)
    assert error.retryable is False
