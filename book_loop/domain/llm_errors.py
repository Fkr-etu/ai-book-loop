from __future__ import annotations

from enum import Enum


class LLMFailureCategory(str, Enum):
    TRANSPORT = "transport"
    RATE_LIMIT = "rate_limit"
    SERVER = "server"
    SCHEMA = "schema"
    CONTENT = "content"
    BUSINESS = "business"
    UNKNOWN = "unknown"


_RETRYABLE_CATEGORIES = frozenset({
    LLMFailureCategory.TRANSPORT,
    LLMFailureCategory.RATE_LIMIT,
    LLMFailureCategory.SERVER,
})


class LLMProviderError(RuntimeError):
    def __init__(self, message: str, *, category: LLMFailureCategory) -> None:
        super().__init__(message)
        self.category = category

    @property
    def retryable(self) -> bool:
        return self.category in _RETRYABLE_CATEGORIES


class LLMSchemaError(LLMProviderError, ValueError):
    pass


def llm_failure_category_for_http_status(status_code: int) -> LLMFailureCategory:
    if status_code == 408:
        return LLMFailureCategory.TRANSPORT
    if status_code == 429:
        return LLMFailureCategory.RATE_LIMIT
    if 500 <= status_code <= 599:
        return LLMFailureCategory.SERVER
    return LLMFailureCategory.BUSINESS
