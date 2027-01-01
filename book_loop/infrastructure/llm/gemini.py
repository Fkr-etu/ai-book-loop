from __future__ import annotations

from typing import Any, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
import httpx
from pydantic import BaseModel

from book_loop.domain.llm_errors import (
    LLMFailureCategory,
    LLMProviderError,
    LLMSchemaError,
    llm_failure_category_for_http_status,
)
from book_loop.domain.protocols import LLMProvider

StructuredModel = TypeVar("StructuredModel", bound=BaseModel)


class GeminiProvider(LLMProvider):
    """Gemini Interactions API adapter kept behind the application-facing LLMProvider protocol."""

    def __init__(self, *, api_key: str, model: str) -> None:
        if not api_key.strip():
            raise ValueError("A Gemini API key is required for live generation")
        if not model.strip():
            raise ValueError("A Gemini model is required for live generation")
        self.model = model
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        self.last_usage: dict[str, int] | None = None

    def _capture_usage(self, interaction: object) -> None:
        usage = getattr(interaction, "usage", None)
        input_tokens = getattr(usage, "input_tokens", None)
        output_tokens = getattr(usage, "output_tokens", None)
        if isinstance(input_tokens, int) and isinstance(output_tokens, int):
            self.last_usage = {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            }
        else:
            self.last_usage = None

    def _create_interaction(self, **kwargs: Any) -> Any:
        try:
            return self.client.interactions.create(**kwargs)
        except genai_errors.APIError as exc:
            status_code = int(exc.code or 0)
            raise LLMProviderError(
                f"Gemini provider returned HTTP {status_code}",
                category=llm_failure_category_for_http_status(status_code),
            ) from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            raise LLMProviderError(
                f"Gemini provider returned HTTP {status_code}",
                category=llm_failure_category_for_http_status(status_code),
            ) from exc
        except (httpx.TransportError, TimeoutError, ConnectionError) as exc:
            raise LLMProviderError(
                "Gemini provider request failed",
                category=LLMFailureCategory.TRANSPORT,
            ) from exc

    def generate(self, *, system_prompt: str, user_prompt: str, task: str = "default") -> str:
        del task
        interaction = self._create_interaction(
            model=self.model,
            input=user_prompt,
            system_instruction=system_prompt,
        )
        self._capture_usage(interaction)
        text = interaction.output_text
        if not text or not text.strip():
            raise LLMProviderError(
                "Gemini returned an empty response",
                category=LLMFailureCategory.CONTENT,
            )
        return text.strip()

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[StructuredModel],
        thinking_level: str = "medium",
        max_output_tokens: int | None = None,
        task: str = "default",
    ) -> StructuredModel:
        """Generate and validate a response using Gemini's native JSON-schema output."""
        del task
        generation_config: dict[str, object] = {"thinking_level": thinking_level}
        if max_output_tokens is not None:
            generation_config["max_output_tokens"] = max_output_tokens

        interaction = self._create_interaction(
            model=self.model,
            input=user_prompt,
            system_instruction=system_prompt,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema.model_json_schema(),
            },
            generation_config=generation_config,
        )
        self._capture_usage(interaction)
        text = interaction.output_text
        if not text or not text.strip():
            raise LLMProviderError(
                "Gemini returned an empty structured response",
                category=LLMFailureCategory.CONTENT,
            )
        try:
            return schema.model_validate_json(text)
        except ValueError as exc:
            raise LLMSchemaError(
                f"Gemini returned structured output that does not match {schema.__name__}",
                category=LLMFailureCategory.SCHEMA,
            ) from exc
