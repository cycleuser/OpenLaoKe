"""Multi-provider API client supporting Anthropic, OpenAI, and local models."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import random
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from openlaoke.types.core_types import (
    AssistantMessage,
    CostInfo,
    MessageRole,
    StreamChunk,
    StreamEventType,
    TokenUsage,
    ToolUseBlock,
)
from openlaoke.types.providers import (
    OPENCODE_DEFAULT_BASE_URL,
    MultiProviderConfig,
    ProviderConfig,
    ProviderType,
    get_opencode_base_url,
    get_opencode_models_url,
)

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
_MAX_RETRIES = 3
_BASE_DELAY = 1.0  # seconds
_MAX_DELAY = 30.0

# Some OpenAI-compatible gateways sit behind Cloudflare bot management, which
# challenges plain library User-Agents (python-httpx/...) with a 403 HTML page
# even when the API key is valid. A browser-like UA plus HTTP/1.1 and an
# explicit JSON Accept header is what those gateways let through. Override with
# OPENLAOKE_HTTP_USER_AGENT if a provider expects its own client string.
_DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _default_http_headers() -> dict[str, str]:
    return {
        "User-Agent": os.environ.get("OPENLAOKE_HTTP_USER_AGENT", _DEFAULT_USER_AGENT),
        "Accept": "application/json",
    }


@dataclass
class ModelPricing:
    """Pricing information for a model (per million tokens)."""

    input_price: float = 3.0
    output_price: float = 15.0
    cache_read_price: float = 0.30
    cache_creation_price: float = 3.75


DEFAULT_PRICING = ModelPricing(3.0, 15.0, 0.30, 3.75)

MODEL_PRICES: dict[str, ModelPricing] = {
    "claude-sonnet-4-20250514": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-opus-4-20250514": ModelPricing(15.0, 75.0, 1.50, 18.75),
    "claude-3-5-sonnet-20241022": ModelPricing(3.0, 15.0, 0.30, 3.75),
    "claude-3-5-haiku-20241022": ModelPricing(0.80, 4.0, 0.08, 1.0),
    "gpt-4o": ModelPricing(2.5, 10.0, 0.0, 0.0),
    "gpt-4o-mini": ModelPricing(0.15, 0.60, 0.0, 0.0),
    "gpt-4-turbo": ModelPricing(10.0, 30.0, 0.0, 0.0),
    "o1-preview": ModelPricing(15.0, 60.0, 0.0, 0.0),
    "o1-mini": ModelPricing(3.0, 12.0, 0.0, 0.0),
    "MiniMax-M2.7-highspeed": ModelPricing(0.2, 0.6, 0.0, 0.0),
    "MiniMax-M2.7": ModelPricing(0.5, 1.5, 0.0, 0.0),
    "MiniMax-M2.5-highspeed": ModelPricing(0.1, 0.3, 0.0, 0.0),
    "MiniMax-M2.5": ModelPricing(0.3, 0.9, 0.0, 0.0),
    "qwen3.5-plus": ModelPricing(0.4, 1.2, 0.0, 0.0),
    "qwen3-max-2026-01-23": ModelPricing(2.0, 6.0, 0.0, 0.0),
    "glm-5": ModelPricing(0.1, 0.3, 0.0, 0.0),
    "glm-4.7": ModelPricing(0.2, 0.6, 0.0, 0.0),
    "gemini-2.0-flash": ModelPricing(0.1, 0.4, 0.0, 0.0),
    "gemini-2.0-pro": ModelPricing(1.25, 5.0, 0.0, 0.0),
    "gemini-1.5-flash": ModelPricing(0.075, 0.3, 0.0, 0.0),
    "gemini-1.5-pro": ModelPricing(1.25, 5.0, 0.0, 0.0),
    "grok-2-latest": ModelPricing(2.0, 10.0, 0.0, 0.0),
    "grok-2-1212": ModelPricing(2.0, 10.0, 0.0, 0.0),
    "grok-beta": ModelPricing(5.0, 15.0, 0.0, 0.0),
    "mistral-large-latest": ModelPricing(2.0, 6.0, 0.0, 0.0),
    "mistral-small-latest": ModelPricing(0.2, 0.6, 0.0, 0.0),
    "codestral-latest": ModelPricing(0.2, 0.6, 0.0, 0.0),
    "open-mistral-nemo": ModelPricing(0.03, 0.06, 0.0, 0.0),
    "llama-3.3-70b-versatile": ModelPricing(0.59, 0.79, 0.0, 0.0),
    "llama-3.1-8b-instant": ModelPricing(0.05, 0.08, 0.0, 0.0),
    "mixtral-8x7b-32768": ModelPricing(0.27, 0.27, 0.0, 0.0),
    "gemma2-9b-it": ModelPricing(0.2, 0.2, 0.0, 0.0),
    "command-r-plus": ModelPricing(3.0, 15.0, 0.0, 0.0),
    "command-r": ModelPricing(0.5, 1.5, 0.0, 0.0),
    "command": ModelPricing(1.0, 2.0, 0.0, 0.0),
    "command-light": ModelPricing(0.3, 0.6, 0.0, 0.0),
    "big-pickle": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "mimo-v2-flash-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "minimax-m2.1-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "mimo-v2-omni-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "qwen3.6-plus-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "grok-code": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "kimi-k2.5-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "glm-5-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "gpt-5-nano": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "nemotron-3-super-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "minimax-m2.5-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "trinity-large-preview-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "glm-4.7-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
    "mimo-v2-pro-free": ModelPricing(0.0, 0.0, 0.0, 0.0),
}


def _flatten_content(content: Any) -> str:
    """Collapse message content to plain text for providers that only take text.

    Gemini, Bedrock and Cohere wrap each turn as a single text part, but the
    conversation carries Anthropic-style content blocks once cache markers are
    applied. Without this the request body would contain
    ``{"text": [{"type": "text", ...}]}``, which those APIs reject.
    """
    if isinstance(content, str):
        return content
    if content is None:
        return ""
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if "text" in block:
                    parts.append(str(block.get("text", "")))
                elif "content" in block:
                    parts.append(str(block.get("content", "")))
        return "\n".join(part for part in parts if part)
    return str(content)


def _is_local_url(url: str) -> bool:
    """True when the endpoint points at a local server (no API key expected)."""
    host = (urlparse(url).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "0.0.0.0", "::1", "host.docker.internal")


class MultiProviderClient:
    """HTTP client supporting multiple LLM providers."""

    def __init__(self, config: MultiProviderConfig, proxy: str | None = None) -> None:
        self.config = config
        self._proxy = proxy
        self._client: httpx.AsyncClient | None = None
        try:
            timeout = float(os.environ.get("OPENLAOKE_REQUEST_TIMEOUT", "300"))
            self._timeout = timeout if math.isfinite(timeout) and 1 <= timeout <= 3600 else 300.0
        except ValueError:
            self._timeout = 300.0

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            proxy = self._proxy
            if proxy is None or proxy == "":
                proxy = None
            limits = httpx.Limits(max_connections=10, max_keepalive_connections=5)
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=min(30.0, self._timeout)),
                limits=limits,
                proxy=proxy,
                trust_env=False,
                headers=_default_http_headers(),
            )
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    def _retry_with_backoff(self, status: int, attempt: int = 0) -> tuple[bool, float]:
        if status not in _RETRYABLE_STATUS:
            return False, 0
        delay = min(_BASE_DELAY * (2**attempt), _MAX_DELAY)
        delay += random.uniform(0, delay * 0.3)  # jitter
        return True, delay

    @staticmethod
    async def health_check(config: MultiProviderConfig, timeout: float = 5.0) -> dict[str, Any]:
        """Check reachability of each configured provider.

        Returns a dict ``{provider_name: {"ok": bool, "latency_ms": float}}``.
        """
        results: dict[str, Any] = {}
        import time as _time

        for name, provider in config.providers.items():
            if provider.is_local:
                results[name] = {"ok": True, "latency_ms": 0, "note": "local"}
                continue
            if not provider.is_configured():
                results[name] = {"ok": False, "latency_ms": 0, "note": "not configured"}
                continue
            start = _time.time()
            try:
                headers: dict[str, str] = {"Content-Type": "application/json"}
                api_key = provider.api_key
                if provider.provider_type == ProviderType.OPENCODE:
                    api_key = api_key or os.environ.get("OPENCODE_API_KEY", "")
                    base_url = get_opencode_base_url(provider.base_url)
                    url = get_opencode_models_url(base_url)
                else:
                    base_url = provider.base_url or "https://api.openai.com/v1"
                    url = base_url.rstrip("/") + "/models"
                if api_key:
                    headers["Authorization"] = f"Bearer {api_key}"
                async with httpx.AsyncClient(timeout=httpx.Timeout(timeout)) as c:
                    resp = await c.get(url, headers=headers)
                results[name] = {
                    "ok": resp.status_code < 400,
                    "latency_ms": (_time.time() - start) * 1000,
                    "status": resp.status_code,
                }
            except Exception as exc:
                results[name] = {
                    "ok": False,
                    "latency_ms": (_time.time() - start) * 1000,
                    "error": str(exc)[:200],
                }
        return results

    def _get_api_key(self, provider: ProviderConfig) -> str:
        env_key = ""
        if provider.provider_type == ProviderType.ANTHROPIC:
            env_key = os.environ.get("ANTHROPIC_API_KEY", "")
        elif provider.provider_type == ProviderType.OPENAI:
            env_key = os.environ.get("OPENAI_API_KEY", "")
        elif provider.provider_type == ProviderType.DEEPSEEK:
            env_key = os.environ.get("DEEPSEEK_API_KEY", "")
        elif provider.provider_type == ProviderType.OLLAMA_CLOUD:
            env_key = os.environ.get("OLLAMA_API_KEY", "")
        elif provider.provider_type == ProviderType.MINIMAX:
            env_key = os.environ.get("MINIMAX_API_KEY", "")
        elif provider.provider_type == ProviderType.ALIYUN_CODING_PLAN:
            env_key = os.environ.get("ALIYUN_API_KEY", "")
        elif provider.provider_type == ProviderType.AZURE_OPENAI:
            env_key = os.environ.get("AZURE_OPENAI_API_KEY", "")
        elif provider.provider_type == ProviderType.GOOGLE:
            env_key = os.environ.get("GOOGLE_API_KEY", "")
        elif provider.provider_type == ProviderType.GOOGLE_VERTEX:
            env_key = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
        elif provider.provider_type == ProviderType.AWS_BEDROCK:
            env_key = os.environ.get("AWS_ACCESS_KEY_ID", "")
        elif provider.provider_type == ProviderType.XAI:
            env_key = os.environ.get("XAI_API_KEY", "")
        elif provider.provider_type == ProviderType.MISTRAL:
            env_key = os.environ.get("MISTRAL_API_KEY", "")
        elif provider.provider_type == ProviderType.GROQ:
            env_key = os.environ.get("GROQ_API_KEY", "")
        elif provider.provider_type == ProviderType.CEREBRAS:
            env_key = os.environ.get("CEREBRAS_API_KEY", "")
        elif provider.provider_type == ProviderType.COHERE:
            env_key = os.environ.get("COHERE_API_KEY", "")
        elif provider.provider_type == ProviderType.DEEPINFRA:
            env_key = os.environ.get("DEEPINFRA_API_KEY", "")
        elif provider.provider_type == ProviderType.TOGETHERAI:
            env_key = os.environ.get("TOGETHERAI_API_KEY", "")
        elif provider.provider_type == ProviderType.PERPLEXITY:
            env_key = os.environ.get("PERPLEXITY_API_KEY", "")
        elif provider.provider_type == ProviderType.OPENROUTER:
            env_key = os.environ.get("OPENROUTER_API_KEY", "")
        elif provider.provider_type == ProviderType.GITHUB_COPILOT:
            env_key = os.environ.get("GITHUB_TOKEN", "")
        elif provider.provider_type == ProviderType.OPENCODE:
            env_key = os.environ.get("OPENCODE_API_KEY", "")
        elif provider.provider_type == ProviderType.OPENAI_COMPATIBLE:
            env_key = os.environ.get("OPENAI_API_KEY", "")

        return provider.api_key or env_key

    def _get_base_url(self, provider: ProviderConfig) -> str:
        env_url = ""
        if provider.provider_type == ProviderType.ANTHROPIC:
            env_url = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
        elif provider.provider_type == ProviderType.OPENAI:
            env_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
        elif provider.provider_type == ProviderType.DEEPSEEK:
            env_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
        elif provider.provider_type == ProviderType.OLLAMA_CLOUD:
            env_url = os.environ.get("OLLAMA_CLOUD_BASE_URL", "https://ollama.com/v1")
        elif provider.provider_type == ProviderType.MINIMAX:
            env_url = os.environ.get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")
        elif provider.provider_type == ProviderType.ALIYUN_CODING_PLAN:
            env_url = os.environ.get("ALIYUN_BASE_URL", "https://coding.dashscope.aliyuncs.com/v1")
        elif provider.provider_type == ProviderType.AZURE_OPENAI:
            env_url = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
        elif provider.provider_type == ProviderType.GOOGLE:
            env_url = os.environ.get(
                "GOOGLE_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
            )
        elif provider.provider_type == ProviderType.GOOGLE_VERTEX:
            env_url = os.environ.get("GOOGLE_VERTEX_BASE_URL", "")
        elif provider.provider_type == ProviderType.AWS_BEDROCK:
            env_url = os.environ.get("AWS_BEDROCK_REGION", "")
        elif provider.provider_type == ProviderType.XAI:
            env_url = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1")
        elif provider.provider_type == ProviderType.MISTRAL:
            env_url = os.environ.get("MISTRAL_BASE_URL", "https://api.mistral.ai/v1")
        elif provider.provider_type == ProviderType.GROQ:
            env_url = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
        elif provider.provider_type == ProviderType.CEREBRAS:
            env_url = os.environ.get("CEREBRAS_BASE_URL", "https://api.cerebras.ai/v1")
        elif provider.provider_type == ProviderType.COHERE:
            env_url = os.environ.get("COHERE_BASE_URL", "https://api.cohere.ai/v2")
        elif provider.provider_type == ProviderType.DEEPINFRA:
            env_url = os.environ.get("DEEPINFRA_BASE_URL", "https://api.deepinfra.com/v1/openai")
        elif provider.provider_type == ProviderType.TOGETHERAI:
            env_url = os.environ.get("TOGETHERAI_BASE_URL", "https://api.together.xyz/v1")
        elif provider.provider_type == ProviderType.PERPLEXITY:
            env_url = os.environ.get("PERPLEXITY_BASE_URL", "https://api.perplexity.ai")
        elif provider.provider_type == ProviderType.OPENROUTER:
            env_url = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
        elif provider.provider_type == ProviderType.GITHUB_COPILOT:
            env_url = os.environ.get("GITHUB_COPILOT_BASE_URL", "https://api.githubcopilot.com")
        elif provider.provider_type == ProviderType.OPENCODE:
            env_url = os.environ.get("OPENCODE_BASE_URL", OPENCODE_DEFAULT_BASE_URL)
        elif provider.provider_type == ProviderType.OPENAI_COMPATIBLE:
            env_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")

        if provider.provider_type == ProviderType.OPENCODE:
            return get_opencode_base_url(provider.base_url or env_url)
        return provider.base_url or env_url

    @staticmethod
    def detect_provider_type(base_url: str) -> ProviderType:
        """Detect the provider kind from the base URL.

        Used to auto-tune parameters like thinking budget format without
        requiring explicit provider config.
        """
        url = base_url.lower()
        if "api.deepseek.com" in url:
            return ProviderType.OPENAI_COMPATIBLE  # DeepSeek supports OpenAI API
        if "api.anthropic.com" in url or "claude" in url:
            return ProviderType.ANTHROPIC
        if "api.openai.com" in url or "openrouter.ai" in url:
            return ProviderType.OPENAI
        if ":11434" in url or "ollama" in url:
            return ProviderType.OLLAMA
        if ":1234" in url or "lm-studio" in url:
            return ProviderType.LM_STUDIO
        if "api.mistral.ai" in url:
            return ProviderType.MISTRAL
        if "api.groq.com" in url:
            return ProviderType.GROQ
        if "generativelanguage.googleapis.com" in url:
            return ProviderType.GOOGLE
        if "api.x.ai" in url:
            return ProviderType.XAI
        return ProviderType.OPENAI_COMPATIBLE

    def _build_headers(self, provider: ProviderConfig) -> dict[str, str]:
        api_key = self._get_api_key(provider)

        if provider.provider_type == ProviderType.ANTHROPIC:
            return {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
        elif provider.provider_type == ProviderType.AZURE_OPENAI:
            return {
                "api-key": api_key,
                "Content-Type": "application/json",
            }
        elif provider.provider_type == ProviderType.GOOGLE:
            return {
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            }
        elif (
            provider.provider_type == ProviderType.GOOGLE_VERTEX
            or provider.provider_type == ProviderType.COHERE
        ):
            if not api_key or not api_key.strip():
                raise ValueError(
                    f"API key required for {provider.provider_type.value}. "
                    "Set the appropriate environment variable or configure the provider."
                )
            return {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
        elif provider.is_local:
            return {
                "Content-Type": "application/json",
            }
        else:
            if not api_key or not api_key.strip():
                if _is_local_url(self._get_base_url(provider)):
                    return {
                        "Authorization": "Bearer not-needed",
                        "Content-Type": "application/json",
                    }
                raise ValueError(
                    f"API key required for {provider.provider_type.value}. "
                    "Set the appropriate environment variable or configure the provider."
                )
            return {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }

    def _build_anthropic_body(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
        thinking_budget: int,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if temperature != 1.0:
            body["temperature"] = temperature
        if tools:
            body["tools"] = tools
        if thinking_budget > 0:
            body["thinking"] = {"type": "enabled", "budget_tokens": thinking_budget}
        return body

    def _build_openai_body(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
        thinking_budget: int = 0,
        reasoning_effort: str = "",
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if temperature != 1.0:
            body["temperature"] = temperature
        if tools:
            body["tools"] = self._convert_tools_to_openai_format(tools)

        provider = self.config.get_active_provider() if self.config else None
        base_url = (provider.base_url or "").lower() if provider else ""
        if thinking_budget > 0:
            if "deepseek" in base_url:
                body["chat_template_kwargs"] = {"thinking_budget": thinking_budget}
            elif thinking_budget <= 500:
                body["reasoning_effort"] = "low"
            elif thinking_budget <= 2000:
                body["reasoning_effort"] = "medium"
            else:
                body["reasoning_effort"] = "high"
        elif provider is not None and (provider.is_local or _is_local_url(base_url)):
            # Local thinking models reason without bound by default (qwen3 etc.).
            # On a laptop that turns a 3-second answer into minutes and often
            # burns the whole token budget before emitting any tool call, so ask
            # them to skip thinking unless the provider overrides it. Some local
            # models (LFM3) return an empty answer once thinking is disabled
            # after a tool result, hence the per-provider escape hatch.
            body["reasoning_effort"] = provider.local_reasoning_effort or "none"
        elif reasoning_effort:
            body["reasoning_effort"] = reasoning_effort
        return body

    def _convert_tools_to_openai_format(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert internal tool format to OpenAI API format."""
        result = []
        for tool in tools:
            # Check if already in OpenAI format
            if tool.get("type") == "function" and "function" in tool:
                result.append(tool)
            else:
                # Convert from internal format
                result.append(
                    {
                        "type": "function",
                        "function": {
                            "name": tool.get("name", ""),
                            "description": tool.get("description", ""),
                            "parameters": tool.get("input_schema", {}),
                        },
                    }
                )
        return result

    def _convert_messages_for_provider(
        self,
        messages: list[dict[str, Any]],
        provider_type: ProviderType,
    ) -> list[dict[str, Any]]:
        from openlaoke.core.messages import enforce_role_alternation

        converted = (
            self._convert_to_anthropic_format(messages)
            if provider_type == ProviderType.ANTHROPIC
            else self._convert_to_openai_format(messages)
        )
        return enforce_role_alternation(converted)

    def _convert_to_anthropic_format(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            # System role travels in the "system" body parameter. A
            # system_injected turn is not a system message: it is runtime
            # context (date, model, memory digest, background notices) the
            # model is supposed to read, so it is kept as a user turn and
            # merged by enforce_role_alternation. Dropping it here is why a
            # model told "Current model: halogen-flash-v2" answered with an
            # invented model name: the block never reached the request.
            if role == "system" and msg.get("subtype") == "compact":
                result.append({"role": "user", "content": content})
                continue
            if role == "system":
                continue

            # Content is already in Anthropic content-block format with cache_control
            if isinstance(content, list):
                result.append({"role": role, "content": content})
                continue

            # Handle OpenAI native tool format
            if role == "tool":
                result.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg.get("tool_call_id", ""),
                                "content": content,
                            }
                        ],
                    }
                )
            # Handle our internal tool_result format
            elif role == "tool_result":
                result.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": msg.get("tool_use_id", ""),
                                "content": content,
                            }
                        ],
                    }
                )
            # Handle tool_use (legacy)
            elif role == "tool_use":
                result.append(
                    {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "tool_use",
                                "id": msg.get("id", ""),
                                "name": msg.get("name", ""),
                                "input": msg.get("input", {}),
                            }
                        ],
                    }
                )
            # Handle assistant with tool_calls (OpenAI native)
            elif role == "assistant" and "tool_calls" in msg:
                content_blocks = []
                if msg.get("content"):
                    content_blocks.append({"type": "text", "text": msg["content"]})
                for tc in msg.get("tool_calls", []):
                    func = tc.get("function", {})
                    try:
                        args = json.loads(func.get("arguments", "{}"))
                    except json.JSONDecodeError:
                        args = {}
                    content_blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.get("id", ""),
                            "name": func.get("name", ""),
                            "input": args,
                        }
                    )
                result.append({"role": "assistant", "content": content_blocks})
            else:
                result.append({"role": role, "content": content})

        return result

    def _convert_to_openai_format(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            # A system_injected turn is runtime context (date, model, memory
            # digest, background notices), not a system message: it stays in
            # the conversation as a user turn so the model can read it.
            # Handle OpenAI native tool format
            if role == "tool":
                result.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.get("tool_call_id", ""),
                        "content": content,
                    }
                )
            # Handle our internal tool_result format
            elif role == "tool_result":
                result.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.get("tool_use_id", ""),
                        "content": content,
                    }
                )
            # Handle tool_use (legacy)
            elif role == "tool_use":
                if not result or result[-1].get("role") != "assistant":
                    result.append({"role": "assistant", "content": "", "tool_calls": []})
                result[-1].setdefault("tool_calls", []).append(
                    {
                        "id": msg.get("id", ""),
                        "type": "function",
                        "function": {
                            "name": msg.get("name", ""),
                            "arguments": json.dumps(msg.get("input", {})),
                        },
                    }
                )
            # Handle assistant with tool_calls (OpenAI native)
            elif role == "assistant" and "tool_calls" in msg:
                result.append(msg)
            else:
                result.append({"role": role, "content": content})

        return result

    def _parse_anthropic_response(
        self, data: dict[str, Any]
    ) -> tuple[AssistantMessage, TokenUsage, CostInfo]:
        content = ""
        tool_uses = []

        for block in data.get("content", []):
            if block["type"] == "text":
                content += block["text"]
            elif block["type"] == "tool_use":
                tool_uses.append(
                    ToolUseBlock(
                        id=block["id"],
                        name=block["name"],
                        input=block["input"],
                    )
                )

        usage = self._parse_token_usage(data.get("usage", {}))
        cost = self._calculate_cost(data.get("usage", {}), data.get("model", ""))

        return (
            AssistantMessage(
                role=MessageRole.ASSISTANT,
                content=content,
                tool_uses=tool_uses,
                stop_reason=data.get("stop_reason"),
            ),
            usage,
            cost,
        )

    def _parse_openai_response(
        self, data: dict[str, Any]
    ) -> tuple[AssistantMessage, TokenUsage, CostInfo]:
        content = ""
        tool_uses = []

        choices = data.get("choices") or []
        message: dict[str, Any] = {}
        if choices:
            choice = choices[0]
            message = choice.get("message", {})
            content = message.get("content", "") or ""

            # Small reasoning models (Qwen3 etc.) output reasoning first;
            # content may be empty if the token budget was consumed by
            # the thinking phase.  Fall back to reasoning as visible text.
            if not content.strip():
                reasoning = (
                    message.get("reasoning_content", "")
                    or message.get("reasoning", "")
                    or message.get("thinking", "")
                )
                if reasoning and reasoning.strip():
                    content = reasoning.strip()

            for tool_call in message.get("tool_calls") or []:
                func = tool_call.get("function", {})
                try:
                    args = json.loads(func.get("arguments", "{}"))
                except json.JSONDecodeError:
                    args = {}
                tool_uses.append(
                    ToolUseBlock(
                        id=tool_call.get("id", ""),
                        name=func.get("name", ""),
                        input=args,
                    )
                )

        usage_data = data.get("usage", {}) or {}
        usage = self._parse_openai_usage(usage_data)
        cost = self._calculate_cost(usage_data, data.get("model", ""))

        return (
            AssistantMessage(
                role=MessageRole.ASSISTANT,
                content=content,
                tool_uses=tool_uses,
                stop_reason=choices[0].get("finish_reason") if choices else None,
                thinking=message.get("reasoning_content", "") if choices else "",
            ),
            usage,
            cost,
        )

    def _parse_token_usage(self, usage: dict[str, int]) -> TokenUsage:
        return TokenUsage(
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            cache_read_tokens=usage.get("cache_read_input_tokens", 0),
            cache_creation_tokens=usage.get("cache_creation_input_tokens", 0),
        )

    def _parse_openai_usage(self, usage: dict[str, Any]) -> TokenUsage:
        """Build a TokenUsage from an OpenAI-shaped ``usage`` object.

        Cached prompt tokens arrive as ``prompt_tokens_details.cached_tokens``
        (OpenAI, DeepSeek, llama.cpp) or as a top-level
        ``cache_read_input_tokens`` on gateways that mirror Anthropic's names.
        Losing them makes the prompt-cache accounting and the compaction budget
        blind to a warm prefix.
        """
        details = usage.get("prompt_tokens_details") or {}
        return TokenUsage(
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
            cache_read_tokens=int(
                details.get("cached_tokens", 0) or usage.get("cache_read_input_tokens", 0) or 0
            ),
            cache_creation_tokens=int(usage.get("cache_creation_input_tokens", 0) or 0),
        )

    def _calculate_cost(self, usage: dict[str, int], model: str) -> CostInfo:
        provider = self.config.get_active_provider() if self.config else None
        if provider is not None and (provider.is_local or _is_local_url(provider.base_url)):
            return CostInfo()
        pricing = MODEL_PRICES.get(model, DEFAULT_PRICING)
        input_tokens = usage.get("input_tokens", usage.get("prompt_tokens", 0))
        output_tokens = usage.get("output_tokens", usage.get("completion_tokens", 0))

        return CostInfo(
            input_cost=input_tokens / 1_000_000 * pricing.input_price,
            output_cost=output_tokens / 1_000_000 * pricing.output_price,
        )

    async def send_message(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        max_tokens: int = 8192,
        temperature: float = 1.0,
        thinking_budget: int = 0,
        reasoning_effort: str = "",
    ) -> tuple[AssistantMessage, TokenUsage, CostInfo]:
        provider = self.config.get_active_provider()
        if not provider:
            raise ValueError("No active provider configured")

        model = model or self.config.get_active_model()
        base_url = self._get_base_url(provider)
        client = self._get_client()
        headers = self._build_headers(provider)

        converted_messages = self._convert_messages_for_provider(messages, provider.provider_type)

        if provider.provider_type == ProviderType.ANTHROPIC:
            endpoint = f"{base_url}/v1/messages"
            body = self._build_anthropic_body(
                model, converted_messages, tools, max_tokens, temperature, thinking_budget
            )
            body["system"] = system_prompt
        elif provider.provider_type == ProviderType.AZURE_OPENAI:
            api_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")
            endpoint = (
                f"{base_url}/openai/deployments/{model}/chat/completions?api-version={api_version}"
            )
            body = self._build_openai_body(
                model,
                converted_messages,
                tools,
                max_tokens,
                temperature,
                thinking_budget,
                reasoning_effort,
            )
            body["messages"] = [
                {"role": "system", "content": system_prompt},
                *body["messages"],
            ]
        elif provider.provider_type == ProviderType.GOOGLE:
            endpoint = f"{base_url}/models/{model}:generateContent"
            body = self._build_google_body(
                system_prompt, converted_messages, tools, max_tokens, temperature
            )
        elif provider.provider_type == ProviderType.GOOGLE_VERTEX:
            project_id = os.environ.get("GOOGLE_VERTEX_PROJECT", "")
            location = os.environ.get("GOOGLE_VERTEX_LOCATION", "us-central1")
            endpoint = f"https://{location}-aiplatform.googleapis.com/v1/projects/{project_id}/locations/{location}/publishers/google/models/{model}:generateContent"
            body = self._build_google_body(
                system_prompt, converted_messages, tools, max_tokens, temperature
            )
        elif provider.provider_type == ProviderType.AWS_BEDROCK:
            region = os.environ.get("AWS_REGION", "us-east-1")
            endpoint = f"https://bedrock-runtime.{region}.amazonaws.com/model/{model}/invoke"
            body = self._build_bedrock_body(
                system_prompt, converted_messages, tools, max_tokens, temperature
            )
        elif provider.provider_type == ProviderType.COHERE:
            endpoint = f"{base_url}/chat"
            body = self._build_cohere_body(
                model, system_prompt, converted_messages, tools, max_tokens, temperature
            )
        else:
            endpoint = f"{base_url}/chat/completions"
            body = self._build_openai_body(
                model,
                converted_messages,
                tools,
                max_tokens,
                temperature,
                reasoning_effort=reasoning_effort,
            )
            body["messages"] = [
                {"role": "system", "content": system_prompt},
                *body["messages"],
            ]

        response = await client.post(endpoint, headers=headers, json=body)

        if response.status_code >= 400:
            error_detail = ""
            try:
                error_data = response.json()
                error_detail = f"\nError details: {error_data}"
            except Exception:
                error_detail = f"\nResponse text: {response.text[:500]}"

            logger.warning(
                "API Error: %s %s | Endpoint: %s | Model: %s | Messages: %d%s",
                response.status_code,
                response.reason_phrase,
                endpoint,
                body.get("model", "N/A"),
                len(body.get("messages", [])),
                error_detail,
            )

            # Try fallback provider chain
            if response.status_code in (429, 500, 502, 503, 504):
                fb = self.config.get_fallback_provider()
                if fb:
                    fb_name, fallback_provider = fb
                    if fb_name != self.config.active_provider:
                        logger.info("Falling back to provider %s", fb_name)
                        fb_model = fallback_provider.get_default_model()
                        fb_url = self._get_base_url(fallback_provider)
                        fb_headers = self._build_headers(fallback_provider)
                        fb_messages = self._convert_messages_for_provider(
                            messages, fallback_provider.provider_type
                        )
                        if fallback_provider.provider_type == ProviderType.ANTHROPIC:
                            fb_endpoint = f"{fb_url}/v1/messages"
                            fb_body = self._build_anthropic_body(
                                fb_model,
                                fb_messages,
                                tools,
                                max_tokens,
                                temperature,
                                thinking_budget,
                            )
                            fb_body["system"] = system_prompt
                        else:
                            fb_endpoint = f"{fb_url}/chat/completions"
                            fb_body = self._build_openai_body(
                                fb_model,
                                fb_messages,
                                tools,
                                max_tokens,
                                temperature,
                                thinking_budget,
                                reasoning_effort,
                            )
                            fb_body["messages"] = [
                                {"role": "system", "content": system_prompt},
                                *fb_body["messages"],
                            ]
                        response = await client.post(fb_endpoint, headers=fb_headers, json=fb_body)
                        # The answering provider may be a different family: parse
                        # with the provider that actually replied, otherwise an
                        # OpenAI failure answered by Anthropic came back through
                        # the OpenAI parser and vice versa.
                        provider = fallback_provider
                        model = fb_model

        response.raise_for_status()
        data = response.json()

        if provider.provider_type == ProviderType.ANTHROPIC:
            return self._parse_anthropic_response(data)
        elif provider.provider_type in (ProviderType.GOOGLE, ProviderType.GOOGLE_VERTEX):
            return self._parse_google_response(data, model)
        elif provider.provider_type == ProviderType.AWS_BEDROCK:
            return self._parse_bedrock_response(data, model)
        elif provider.provider_type == ProviderType.COHERE:
            return self._parse_cohere_response(data, model)
        else:
            return self._parse_openai_response(data)

    async def stream_message(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        max_tokens: int = 8192,
        temperature: float = 1.0,
        thinking_budget: int = 0,
        reasoning_effort: str = "",
    ) -> AsyncIterator[StreamChunk]:
        provider = self.config.get_active_provider()
        if not provider:
            raise ValueError("No active provider configured")

        model = model or self.config.get_active_model()
        base_url = self._get_base_url(provider)
        client = self._get_client()
        headers = self._build_headers(provider)

        converted_messages = self._convert_messages_for_provider(messages, provider.provider_type)

        if provider.provider_type == ProviderType.ANTHROPIC:
            endpoint = f"{base_url}/v1/messages"
            body = self._build_anthropic_body(
                model, converted_messages, tools, max_tokens, temperature, thinking_budget
            )
            body["system"] = system_prompt
            body["stream"] = True
        else:
            endpoint = f"{base_url}/chat/completions"
            body = self._build_openai_body(
                model,
                converted_messages,
                tools,
                max_tokens,
                temperature,
                thinking_budget,
                reasoning_effort,
            )
            body["messages"] = [
                {"role": "system", "content": system_prompt},
                *body["messages"],
            ]
            # Ask for a final usage chunk. Without it an OpenAI-compatible
            # server sends no token counts at all in a stream (verified against
            # llama.cpp), so every streaming turn would report zero tokens and
            # zero cost. Servers that do not know the field answer 400; the
            # stream loop below drops it and retries.
            body["stream"] = True
            body["stream_options"] = {"include_usage": True}

        pending_tool_calls: dict[int, dict[str, Any]] = {}
        final_usage: TokenUsage | None = None
        final_cost: CostInfo | None = None

        for attempt in range(_MAX_RETRIES + 1):
            try:
                async with client.stream("POST", endpoint, headers=headers, json=body) as response:
                    if response.status_code == 400 and "stream_options" in body:
                        # Some OpenAI-compatible servers reject the unknown
                        # field instead of ignoring it. Read the body to confirm
                        # that is the complaint, then retry without it.
                        await response.aread()
                        if "stream_options" in response.text.lower():
                            logger.info(
                                "Server rejected stream_options; retrying without it (%s)",
                                endpoint,
                            )
                            body.pop("stream_options", None)
                            continue
                    if response.status_code >= 400 and attempt < _MAX_RETRIES:
                        retry, delay = self._retry_with_backoff(response.status_code, attempt)
                        if retry:
                            logger.warning(
                                "Retry %d/%d after %.1fs for status %d",
                                attempt + 1,
                                _MAX_RETRIES,
                                delay,
                                response.status_code,
                            )
                            await asyncio.sleep(delay)
                            # A retried stream restarts from its first event, so
                            # drop tool calls accumulated by the failed attempt.
                            pending_tool_calls.clear()
                            continue
                    # Anything left that raises here is either non-retryable or
                    # has already burned the retry budget, so the error is final.
                    response.raise_for_status()
                    # Success: stream loop below
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        if line.startswith("data: "):
                            data_str = line[6:]
                            if data_str == "[DONE]":
                                break
                            try:
                                event = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue
                            if provider.provider_type == ProviderType.ANTHROPIC:
                                for chunk in self._parse_anthropic_stream_events(
                                    event, pending_tool_calls, model
                                ):
                                    if chunk.usage:
                                        final_usage = chunk.usage
                                    if chunk.cost:
                                        final_cost = chunk.cost
                                    yield chunk
                            else:
                                for chunk in self._parse_openai_stream_events(
                                    event, pending_tool_calls, model
                                ):
                                    if chunk.usage:
                                        final_usage = chunk.usage
                                    if chunk.cost:
                                        final_cost = chunk.cost
                                    yield chunk
                    break  # successful stream, exit retry loop
            except (httpx.RemoteProtocolError, httpx.ConnectError, httpx.ReadError) as exc:
                if attempt < _MAX_RETRIES:
                    delay = min(_BASE_DELAY * (2**attempt), _MAX_DELAY)
                    delay += random.uniform(0, delay * 0.3)
                    logger.warning(
                        "Network error retry %d/%d after %.1fs: %s",
                        attempt + 1,
                        _MAX_RETRIES,
                        delay,
                        exc,
                    )
                    await asyncio.sleep(delay)
                    pending_tool_calls.clear()
                    continue
                raise

        for tc_idx, tc_data in pending_tool_calls.items():
            args_str = tc_data.get("arguments", "")
            try:
                json.loads(args_str)
            except json.JSONDecodeError:
                args_str = "{}"
            yield StreamChunk(
                event_type=StreamEventType.TOOL_CALL_START,
                tool_call_id=tc_data.get("id", f"call_{tc_idx}"),
                tool_call_name=tc_data.get("name", ""),
                tool_call_arguments=args_str,
            )

        if final_usage or final_cost:
            yield StreamChunk(event_type=StreamEventType.USAGE, usage=final_usage, cost=final_cost)
        else:
            yield StreamChunk(event_type=StreamEventType.USAGE)

    def _parse_anthropic_stream_events(
        self,
        event: dict[str, Any],
        pending_tool_calls: dict[int, dict[str, Any]],
        model: str,
    ) -> list[StreamChunk]:
        event_type = event.get("type", "")
        chunks: list[StreamChunk] = []

        if event_type == "content_block_delta":
            delta = event.get("delta", {})
            if delta.get("type") == "text_delta":
                text = delta.get("text", "")
                if text:
                    chunks.append(StreamChunk(event_type=StreamEventType.TEXT, text=text))
            elif delta.get("type") == "input_json_delta":
                partial = delta.get("partial_json", "")
                idx = event.get("index", 0)
                if idx in pending_tool_calls:
                    pending_tool_calls[idx]["arguments"] = (
                        pending_tool_calls[idx].get("arguments", "") + partial
                    )

        elif event_type == "content_block_start":
            block = event.get("content_block", {})
            if block.get("type") == "tool_use":
                idx = event.get("index", 0)
                pending_tool_calls[idx] = {
                    "id": block.get("id", f"call_{idx}"),
                    "name": block.get("name", ""),
                    "arguments": "",
                }

        elif event_type == "message_delta":
            usage_data = event.get("usage", {})
            if usage_data:
                usage = TokenUsage(
                    input_tokens=usage_data.get("input_tokens", 0),
                    output_tokens=usage_data.get("output_tokens", 0),
                )
                cost = self._calculate_cost(
                    {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
                    model,
                )
                chunks.append(StreamChunk(event_type=StreamEventType.USAGE, usage=usage, cost=cost))

        elif event_type == "message_stop":
            # NOTE: do NOT clear pending_tool_calls here — the caller
            # (stream_message) consumes them after the stream ends to emit
            # TOOL_CALL_START chunks. Clearing early drops all tool calls.
            pass

        return chunks

    def _parse_openai_stream_events(
        self,
        event: dict[str, Any],
        pending_tool_calls: dict[int, dict[str, Any]],
        model: str,
    ) -> list[StreamChunk]:
        chunks: list[StreamChunk] = []
        text = ""
        reasoning = ""
        usage = None
        cost = None

        choices = event.get("choices", [])
        if choices:
            delta = choices[0].get("delta", {})
            content = delta.get("content")
            if content:
                text = content

            reasoning_content = delta.get("reasoning_content") or delta.get("reasoning")
            if reasoning_content:
                reasoning = reasoning_content

            tool_calls = delta.get("tool_calls")
            if tool_calls:
                for tc in tool_calls:
                    idx = tc.get("index", 0)
                    if idx not in pending_tool_calls:
                        pending_tool_calls[idx] = {
                            "id": tc.get("id", ""),
                            "name": "",
                            "arguments": "",
                        }
                    if tc.get("id"):
                        pending_tool_calls[idx]["id"] = tc["id"]
                    func = tc.get("function", {})
                    if func.get("name"):
                        pending_tool_calls[idx]["name"] = func["name"]
                    if func.get("arguments"):
                        pending_tool_calls[idx]["arguments"] = (
                            pending_tool_calls[idx].get("arguments", "") + func["arguments"]
                        )

            # NOTE: do NOT clear pending_tool_calls on finish_reason — the
            # caller (stream_message) consumes them after the stream ends to
            # emit TOOL_CALL_START chunks. Clearing early drops all tool calls.

        usage_data = event.get("usage", {})
        if usage_data:
            usage = self._parse_openai_usage(usage_data)
            cost = self._calculate_cost(
                {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
                model,
            )

        if text:
            chunks.append(StreamChunk(event_type=StreamEventType.TEXT, text=text))
        if reasoning:
            chunks.append(StreamChunk(event_type=StreamEventType.REASONING, text=reasoning))
        if usage:
            chunks.append(StreamChunk(event_type=StreamEventType.USAGE, usage=usage, cost=cost))

        return chunks

    def _build_google_body(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        contents = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                continue
            gemini_role = "user" if role in ["user", "tool", "tool_result"] else "model"
            contents.append({"role": gemini_role, "parts": [{"text": _flatten_content(content)}]})
        body: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        if tools:
            body["tools"] = self._convert_tools_to_google_format(tools)
        return body

    def _convert_tools_to_google_format(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for tool in tools:
            if tool.get("type") == "function" and "function" in tool:
                func = tool["function"]
            else:
                func = {
                    "name": tool.get("name", ""),
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {}),
                }
            result.append(
                {
                    "functionDeclarations": [
                        {
                            "name": func.get("name", ""),
                            "description": func.get("description", ""),
                            "parameters": func.get("parameters", {}),
                        }
                    ]
                }
            )
        return result

    def _parse_google_response(
        self, data: dict[str, Any], model: str = ""
    ) -> tuple[AssistantMessage, TokenUsage, CostInfo]:
        content = ""
        tool_uses = []
        candidates = data.get("candidates", [])
        if candidates:
            candidate = candidates[0]
            content_parts = candidate.get("content", {}).get("parts", [])
            for part in content_parts:
                if "text" in part:
                    content += part["text"]
                elif "functionCall" in part:
                    fc = part["functionCall"]
                    tool_uses.append(
                        ToolUseBlock(
                            id=f"{fc.get('name', 'call')}_{uuid.uuid4().hex[:8]}",
                            name=fc.get("name", ""),
                            input=fc.get("args", {}),
                        )
                    )
        usage_data = data.get("usageMetadata", {})
        usage = TokenUsage(
            input_tokens=usage_data.get("promptTokenCount", 0),
            output_tokens=usage_data.get("candidatesTokenCount", 0),
        )
        cost = self._calculate_cost(
            {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
            model or self.config.get_active_model(),
        )
        return (
            AssistantMessage(
                role=MessageRole.ASSISTANT,
                content=content,
                tool_uses=tool_uses,
                stop_reason=candidates[0].get("finishReason") if candidates else None,
            ),
            usage,
            cost,
        )

    def _build_bedrock_body(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        bedrock_messages = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                continue
            bedrock_role = "user" if role in ["user", "tool", "tool_result"] else "assistant"
            bedrock_messages.append(
                {"role": bedrock_role, "content": [{"text": _flatten_content(content)}]}
            )
        body: dict[str, Any] = {
            "messages": bedrock_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_prompt:
            body["system"] = system_prompt
        if tools:
            body["tools"] = self._convert_tools_to_openai_format(tools)
        return body

    def _parse_bedrock_response(
        self, data: dict[str, Any], model: str
    ) -> tuple[AssistantMessage, TokenUsage, CostInfo]:
        content = ""
        tool_uses = []
        output = data.get("output", {})
        message = output.get("message", {})
        content_blocks = message.get("content", [])
        for block in content_blocks:
            if "text" in block:
                content += block["text"]
            elif "toolUse" in block:
                tu = block["toolUse"]
                tool_uses.append(
                    ToolUseBlock(
                        id=tu.get("toolUseId", ""),
                        name=tu.get("name", ""),
                        input=tu.get("input", {}),
                    )
                )
        usage_data = data.get("usage", {})
        usage = TokenUsage(
            input_tokens=usage_data.get("inputTokens", 0),
            output_tokens=usage_data.get("outputTokens", 0),
        )
        cost = self._calculate_cost(
            {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}, model
        )
        return (
            AssistantMessage(
                role=MessageRole.ASSISTANT,
                content=content,
                tool_uses=tool_uses,
                stop_reason=data.get("stopReason"),
            ),
            usage,
            cost,
        )

    def _build_cohere_body(
        self,
        model: str,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        chat_history = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                continue
            cohere_role = "USER" if role in ["user", "tool", "tool_result"] else "CHATBOT"
            chat_history.append({"role": cohere_role, "message": _flatten_content(content)})
        body: dict[str, Any] = {
            "model": model,
            "message": _flatten_content(messages[-1].get("content", "")) if messages else "",
            "chat_history": chat_history[:-1] if chat_history else [],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system_prompt:
            body["preamble"] = system_prompt
        if tools:
            body["tools"] = self._convert_tools_to_cohere_format(tools)
        return body

    def _convert_tools_to_cohere_format(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for tool in tools:
            if tool.get("type") == "function" and "function" in tool:
                func = tool["function"]
            else:
                func = {
                    "name": tool.get("name", ""),
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {}),
                }
            result.append(
                {
                    "type": "function",
                    "function": {
                        "name": func.get("name", ""),
                        "description": func.get("description", ""),
                        "parameters": func.get("parameters", {}),
                    },
                }
            )
        return result

    def _parse_cohere_response(
        self, data: dict[str, Any], model: str = ""
    ) -> tuple[AssistantMessage, TokenUsage, CostInfo]:
        content = ""
        tool_uses = []
        text = data.get("text", "")
        content = text
        tool_calls = data.get("tool_calls") or []
        for tc in tool_calls:
            tool_uses.append(
                ToolUseBlock(
                    id=tc.get("name", ""), name=tc.get("name", ""), input=tc.get("parameters", {})
                )
            )
        usage_data = data.get("meta", {}).get("tokens", {})
        usage = TokenUsage(
            input_tokens=usage_data.get("input_tokens", 0),
            output_tokens=usage_data.get("output_tokens", 0),
        )
        cost = self._calculate_cost(
            {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens},
            model or self.config.get_active_model(),
        )
        return (
            AssistantMessage(
                role=MessageRole.ASSISTANT,
                content=content,
                tool_uses=tool_uses,
                stop_reason=data.get("finish_reason"),
            ),
            usage,
            cost,
        )
