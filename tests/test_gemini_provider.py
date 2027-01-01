from __future__ import annotations

from types import SimpleNamespace

from google.genai import errors as genai_errors
import httpx
import pytest
from pydantic import BaseModel

from book_loop.domain.llm_errors import LLMFailureCategory, LLMProviderError
from book_loop.infrastructure.llm import gemini


class ReviewPayload(BaseModel):
    score: float
    approved: bool


class FakeResponse:
    output_text = "  generated text  "


class FakeInteractions:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse()


class FakeClient:
    def __init__(self, api_key: str) -> None:
        self.api_key = api_key
        self.interactions = FakeInteractions()


def test_gemini_provider_uses_interactions_api(monkeypatch):
    client = FakeClient("key")
    monkeypatch.setattr(gemini.genai, "Client", lambda api_key, http_options: client)

    provider = gemini.GeminiProvider(api_key="key", model="test-model")
    result = provider.generate(system_prompt="system", user_prompt="user")

    assert result == "generated text"
    assert client.interactions.calls[0] == {
        "model": "test-model",
        "input": "user",
        "system_instruction": "system",
    }


def test_gemini_provider_disables_sdk_automatic_retries(monkeypatch):
    client = FakeClient("key")
    captured = {}

    def factory(api_key, http_options):
        captured["api_key"] = api_key
        captured["http_options"] = http_options
        return client

    monkeypatch.setattr(gemini.genai, "Client", factory)

    gemini.GeminiProvider(api_key="key", model="test-model")

    assert captured["api_key"] == "key"
    assert captured["http_options"].retry_options.attempts == 1


def test_gemini_provider_supports_native_structured_output(monkeypatch):
    client = FakeClient("key")

    def create(**kwargs):
        client.interactions.calls.append(kwargs)
        return SimpleNamespace(output_text='{"score": 8.5, "approved": true}')

    client.interactions.create = create
    monkeypatch.setattr(gemini.genai, "Client", lambda api_key, http_options: client)

    provider = gemini.GeminiProvider(api_key="key", model="gemini-3.6-flash")
    result = provider.generate_structured(
        system_prompt="Review.",
        user_prompt="Draft.",
        schema=ReviewPayload,
        thinking_level="medium",
        max_output_tokens=512,
    )

    assert result == ReviewPayload(score=8.5, approved=True)
    call = client.interactions.calls[0]
    assert call["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": ReviewPayload.model_json_schema(),
    }
    assert call["generation_config"] == {
        "thinking_level": "medium",
        "max_output_tokens": 512,
    }


def test_gemini_provider_rejects_schema_mismatch(monkeypatch):
    client = FakeClient("key")
    client.interactions.create = lambda **kwargs: SimpleNamespace(
        output_text='{"score": "not-a-number", "approved": true}'
    )
    monkeypatch.setattr(gemini.genai, "Client", lambda api_key, http_options: client)

    provider = gemini.GeminiProvider(api_key="key", model="gemini-3.6-flash")
    with pytest.raises(LLMProviderError, match="does not match ReviewPayload") as caught:
        provider.generate_structured(
            system_prompt="Review.",
            user_prompt="Draft.",
            schema=ReviewPayload,
        )

    assert caught.value.category is LLMFailureCategory.SCHEMA
    assert caught.value.retryable is False
    assert isinstance(caught.value, ValueError)


def test_gemini_provider_rejects_missing_configuration():
    with pytest.raises(ValueError, match="API key"):
        gemini.GeminiProvider(api_key="", model="test-model")
    with pytest.raises(ValueError, match="model"):
        gemini.GeminiProvider(api_key="key", model="")


def test_gemini_provider_rejects_empty_response(monkeypatch):
    class EmptyResponse:
        output_text = ""

    client = FakeClient("key")
    client.interactions.create = lambda **_: EmptyResponse()
    monkeypatch.setattr(gemini.genai, "Client", lambda api_key, http_options: client)

    provider = gemini.GeminiProvider(api_key="key", model="test-model")
    with pytest.raises(LLMProviderError, match="empty response") as caught:
        provider.generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is LLMFailureCategory.CONTENT
    assert caught.value.retryable is False


@pytest.mark.parametrize(
    ("status_code", "category"),
    [
        (429, LLMFailureCategory.RATE_LIMIT),
        (503, LLMFailureCategory.SERVER),
        (400, LLMFailureCategory.BUSINESS),
    ],
)
def test_gemini_provider_classifies_api_errors(monkeypatch, status_code: int, category: LLMFailureCategory):
    client = FakeClient("key")

    def create(**kwargs):
        raise genai_errors.APIError(status_code, {"error": {"message": "provider failure"}})

    client.interactions.create = create
    monkeypatch.setattr(gemini.genai, "Client", lambda api_key, http_options: client)
    provider = gemini.GeminiProvider(api_key="key", model="test-model")

    with pytest.raises(LLMProviderError) as caught:
        provider.generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is category


def test_gemini_provider_classifies_transport_timeouts(monkeypatch):
    client = FakeClient("key")

    def create(**kwargs):
        raise httpx.ReadTimeout("timeout")

    client.interactions.create = create
    monkeypatch.setattr(gemini.genai, "Client", lambda api_key, http_options: client)
    provider = gemini.GeminiProvider(api_key="key", model="test-model")

    with pytest.raises(LLMProviderError) as caught:
        provider.generate(system_prompt="system", user_prompt="user")

    assert caught.value.category is LLMFailureCategory.TRANSPORT
    assert caught.value.retryable is True
