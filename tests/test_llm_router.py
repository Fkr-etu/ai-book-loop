from __future__ import annotations

import pytest
from pydantic import BaseModel

from book_loop.domain.llm_errors import LLMFailureCategory, LLMProviderError
from book_loop.infrastructure.llm.router import LLMRoute, LLMRouter


class Payload(BaseModel):
    value: str


class StubProvider:
    def __init__(self, value: str, *, error: Exception | None = None) -> None:
        self.value = value
        self.error = error
        self.calls: list[str] = []

    def _raise_if_configured(self) -> None:
        if self.error is not None:
            raise self.error

    def generate(self, *, system_prompt: str, user_prompt: str) -> str:
        del system_prompt, user_prompt
        self.calls.append("generate")
        self._raise_if_configured()
        return self.value

    def generate_structured(self, *, system_prompt: str, user_prompt: str, schema, thinking_level="medium", max_output_tokens=None):
        del system_prompt, user_prompt, thinking_level, max_output_tokens
        self.calls.append("structured")
        self._raise_if_configured()
        return schema(value=self.value)


def test_router_selects_provider_by_task():
    main = StubProvider("main")
    cheap = StubProvider("cheap")
    router = LLMRouter(
        providers={"main": main, "cheap": cheap},
        routes={"summarizer": LLMRoute(target="cheap")},
        default_route=LLMRoute(target="main"),
    )

    assert router.generate(system_prompt="s", user_prompt="u", task="summarizer") == "cheap"
    assert router.generate(system_prompt="s", user_prompt="u", task="writer") == "main"


def test_router_can_bind_a_semantic_task_without_changing_call_site():
    main = StubProvider("main")
    reasoning = StubProvider("reasoning")
    router = LLMRouter(
        providers={"main": main, "reasoning": reasoning},
        routes={"reviewer": LLMRoute(target="reasoning")},
        default_route=LLMRoute(target="main"),
    )

    reviewer = router.for_task("reviewer")
    assert reviewer.generate(system_prompt="s", user_prompt="u") == "reasoning"
    assert reviewer.generate_structured(system_prompt="s", user_prompt="u", schema=Payload) == Payload(value="reasoning")


@pytest.mark.parametrize(
    "category",
    [
        LLMFailureCategory.TRANSPORT,
        LLMFailureCategory.RATE_LIMIT,
        LLMFailureCategory.SERVER,
    ],
)
def test_router_falls_back_once_for_retryable_errors(category: LLMFailureCategory):
    main = StubProvider("main")
    reasoning = StubProvider(
        "reasoning",
        error=LLMProviderError("provider unavailable", category=category),
    )
    router = LLMRouter(
        providers={"main": main, "reasoning": reasoning},
        routes={"reviewer": LLMRoute(target="reasoning", fallback_target="main")},
        default_route=LLMRoute(target="main"),
    )

    assert router.generate(system_prompt="s", user_prompt="u", task="reviewer") == "main"
    assert reasoning.calls == ["generate"]
    assert main.calls == ["generate"]


@pytest.mark.parametrize(
    "error",
    [
        LLMProviderError("invalid schema", category=LLMFailureCategory.SCHEMA),
        LLMProviderError("empty content", category=LLMFailureCategory.CONTENT),
        LLMProviderError("request rejected", category=LLMFailureCategory.BUSINESS),
        RuntimeError("unclassified failure"),
    ],
)
def test_router_does_not_fallback_for_non_retryable_or_unknown_errors(error: Exception):
    main = StubProvider("main")
    reasoning = StubProvider("reasoning", error=error)
    router = LLMRouter(
        providers={"main": main, "reasoning": reasoning},
        routes={"reviewer": LLMRoute(target="reasoning", fallback_target="main")},
        default_route=LLMRoute(target="main"),
    )

    with pytest.raises(type(error)) as caught:
        router.generate(system_prompt="s", user_prompt="u", task="reviewer")

    assert caught.value is error
    assert reasoning.calls == ["generate"]
    assert main.calls == []


def test_structured_schema_error_never_triggers_fallback():
    main = StubProvider("main")
    error = LLMProviderError("invalid schema", category=LLMFailureCategory.SCHEMA)
    reasoning = StubProvider("reasoning", error=error)
    router = LLMRouter(
        providers={"main": main, "reasoning": reasoning},
        routes={"reviewer": LLMRoute(target="reasoning", fallback_target="main")},
        default_route=LLMRoute(target="main"),
    )

    with pytest.raises(LLMProviderError) as caught:
        router.generate_structured(system_prompt="s", user_prompt="u", schema=Payload, task="reviewer")

    assert caught.value is error
    assert reasoning.calls == ["structured"]
    assert main.calls == []


def test_structured_retryable_error_uses_at_most_one_fallback():
    main = StubProvider("main")
    reasoning = StubProvider(
        "reasoning",
        error=LLMProviderError("rate limited", category=LLMFailureCategory.RATE_LIMIT),
    )
    router = LLMRouter(
        providers={"main": main, "reasoning": reasoning},
        routes={"reviewer": LLMRoute(target="reasoning", fallback_target="main")},
        default_route=LLMRoute(target="main"),
    )

    assert router.generate_structured(
        system_prompt="s", user_prompt="u", schema=Payload, task="reviewer"
    ) == Payload(value="main")
    assert reasoning.calls == ["structured"]
    assert main.calls == ["structured"]
