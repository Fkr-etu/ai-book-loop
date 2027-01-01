from __future__ import annotations

import io
import json
from urllib import error

import pytest
from pydantic import BaseModel

from book_loop.domain.llm_errors import LLMFailureCategory, LLMProviderError
from book_loop.infrastructure.llm import openai_compatible


class Payload(BaseModel):
    value: str


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def _provider() -> openai_compatible.OpenAICompatibleProvider:
    return openai_compatible.OpenAICompatibleProvider(
        api_key="test-key",
        base_url="https://provider.example.test/v1",
        model="test-model",
    )


@pytest.mark.parametrize(
    ("status_code", "category", "retryable"),
    [
        (408, LLMFailureCategory.TRANSPORT, True),
        (429, LLMFailureCategory.RATE_LIMIT, True),
        (503, LLMFailureCategory.SERVER, True),
        (400, LLMFailureCategory.BUSINESS, False),
    ],
)
def test_openai_compatible_classifies_http_errors(
    monkeypatch,
    status_code: int,
    category: LLMFailureCategory,
    retryable: bool,
) -> None:
    def fail(*args, **kwargs):
        raise error.HTTPError(
            "https://provider.example.test/v1/chat/completions",
            status_code,
            "provider failure",
            {},
            io.BytesIO(b"provider failure"),
        )

    monkeypatch.setattr(openai_compatible.request, "urlopen", fail)

    with pytest.raises(LLMProviderError) as caught:
        _provider().generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is category
    assert caught.value.retryable is retryable


def test_openai_compatible_classifies_transport_errors(monkeypatch) -> None:
    def fail(*args, **kwargs):
        raise error.URLError(TimeoutError("timeout"))

    monkeypatch.setattr(openai_compatible.request, "urlopen", fail)

    with pytest.raises(LLMProviderError) as caught:
        _provider().generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is LLMFailureCategory.TRANSPORT
    assert caught.value.retryable is True


def test_openai_compatible_classifies_invalid_json_as_schema_error(monkeypatch) -> None:
    monkeypatch.setattr(
        openai_compatible.request,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(b"not-json"),
    )

    with pytest.raises(LLMProviderError) as caught:
        _provider().generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is LLMFailureCategory.SCHEMA
    assert caught.value.retryable is False
    assert isinstance(caught.value, ValueError)


def test_openai_compatible_classifies_empty_content(monkeypatch) -> None:
    body = json.dumps({"choices": [{"message": {"content": ""}}]}).encode()
    monkeypatch.setattr(
        openai_compatible.request,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(body),
    )

    with pytest.raises(LLMProviderError) as caught:
        _provider().generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is LLMFailureCategory.CONTENT
    assert caught.value.retryable is False


def test_openai_compatible_classifies_structured_mismatch(monkeypatch) -> None:
    body = json.dumps({"choices": [{"message": {"content": "not-json"}}]}).encode()
    monkeypatch.setattr(
        openai_compatible.request,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(body),
    )

    with pytest.raises(LLMProviderError) as caught:
        _provider().generate_structured(
            system_prompt="system",
            user_prompt="user",
            schema=Payload,
        )

    assert caught.value.category is LLMFailureCategory.SCHEMA
    assert caught.value.retryable is False
    assert isinstance(caught.value, ValueError)
