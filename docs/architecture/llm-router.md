# LLM Router

## Purpose

Book Loop keeps LLMs behind the `LLMProvider` port and can optionally route each workload to a different model/provider. This is an infrastructure concern: domain and application code do not depend on Gemini, Kimi, MiniMax or DeepSeek APIs.

The router is disabled by default, so the existing Gemini configuration remains unchanged.

## Routing model

Workloads are expressed as semantic task names:

- `writer`: chapter generation
- `reviewer`: chapter review / coherence analysis
- `corrector`: editorial correction
- `summarizer`: canonical chapter summary
- `outline`: outline generation
- `grill`: Critical Eye / Grill
- `assertion_extraction`: Canon extraction
- `linguistic`: contextualization of deterministic linguistic diagnostics

`Container` binds each application component to a task-specific view of the router. Existing agents therefore keep the same `LLMProvider` contract.

## Targets

A target is configured as `provider:model`, for example:

```text
main=gemini:gemini-3.6-flash
reasoning=kimi:<model-id>
cheap=minimax:<model-id>
```

Supported infrastructure adapters in this first version:

- `gemini`: native Google GenAI adapter
- `kimi`: OpenAI-compatible adapter
- `minimax`: OpenAI-compatible adapter
- `deepseek`: OpenAI-compatible adapter

The compatible adapter deliberately avoids vendor SDK dependencies. Provider-specific reasoning controls should be added to dedicated adapters rather than leaking into the application port.

## Failure classification and fallback

Provider adapters translate failures into `LLMProviderError` with a shared category. `transport` (including timeouts and HTTP 408), `rate_limit` (HTTP 429) and `server` (HTTP 5xx) are retryable; `schema`, `content` and `business` failures are not. Unclassified exceptions also remain non-retryable. Schema failures use `LLMSchemaError`, which also preserves the existing `ValueError` contract for agents that normalize invalid structured output.

A non-main route may make at most one call to its configured fallback, currently `main`, only when the selected provider raises a retryable `LLMProviderError`. Schema, content, business and unknown errors propagate without calling the fallback. A fallback failure propagates directly rather than starting another fallback chain.

This classification controls fallback eligibility only. Automatic retry counts, bounded backoff, jitter, cooldown and idempotency keys are separate later hardening steps; enabling the router does not yet mean that a timeout or 429 is automatically retried in place.

## Retry ownership

The Gemini client is constructed with `HttpRetryOptions(attempts=1)`, disabling the SDK's default automatic retry loop. The OpenAI-compatible adapter uses a single `urllib` request and has no built-in retry loop. The router currently provides only the single classified fallback described above; it does not retry in place.

Automatic retries must remain disabled until each logical operation has an idempotency guard and the target provider's behavior has been verified. A request ID used for support tracking is not an idempotency key and must not be presented as one. This prevents SDK and router retry loops from stacking invisibly and prevents an ambiguous timeout from becoming an unreviewed duplicate operation.

References: [Google Gen AI retry strategy](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/retry-strategy), [Gemini troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting) and [OpenAI request headers](https://platform.openai.com/docs/api-reference/introduction).

## Provider capability matrix

This matrix describes the current adapters, not a guarantee about every remote model or account. A capability requires configuration and fake-based contract tests plus target-provider verification before it is enabled.

| Adapter | Structured output | Thinking controls | Prompt caching | Batch | Idempotency and retry ownership |
| --- | --- | --- | --- | --- | --- |
| Gemini | Native JSON Schema | `thinking_level` passed through | Not abstracted | Not abstracted | Google describes pure generation as generally retryable, but no common idempotency-key guarantee is verified here; SDK retries are disabled with `attempts=1`. |
| OpenAI-compatible (Kimi, MiniMax, DeepSeek) | Strict JSON Schema requested; remote support is provider-dependent | Currently ignored by the adapter | Not abstracted | Not abstracted | No common idempotency guarantee is assumed; the custom HTTP adapter performs no automatic retry. |
| Fake | Deterministic Pydantic validation | Not applicable | Not applicable | Not applicable | No network call and no retry. |

## Configuration

Enable with:

```env
LLM_ROUTER_ENABLED=true
```

Targets and task mappings are Pydantic settings dictionaries and can be supplied as JSON environment variables. Example:

```env
LLM_ROUTER_TARGETS={"main":"gemini:gemini-3.6-flash","cheap":"minimax:<model-id>","reasoning":"kimi:<model-id>"}
LLM_ROUTER_ROUTES={"writer":"main","reviewer":"reasoning","corrector":"main","summarizer":"cheap","grill":"reasoning","outline":"cheap","assertion_extraction":"cheap","linguistic":"cheap","default":"main"}
```

Provider credentials remain separate secrets (`GEMINI_API_KEY`, `KIMI_API_KEY`, `MINIMAX_API_KEY`, `DEEPSEEK_API_KEY`).

## Deliberate non-goals

This first version does not implement:

- automatic cost estimation before a request;
- dynamic routing based on token budget;
- quality scoring or A/B experimentation;
- provider health checks;
- prompt caching abstraction;
- vendor-specific thinking controls;
- usage/cost telemetry.

Those should follow once real workflows are measured. The router is intentionally a small seam that makes those capabilities possible without moving provider concerns into the application layer.
