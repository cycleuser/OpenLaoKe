"""Live model discovery for providers.

The list a provider exposes at ``GET {base_url}/models`` is authoritative when
it answers: it is what the endpoint actually accepts. models.dev is a fallback
for providers without a live endpoint, and its cache is refreshed daily.

Provider endpoints are tried first, local Ollama falls back to ``/api/tags``,
and the configured model list is only a last resort when everything is
unreachable.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from openlaoke.types.providers import (
    ProviderConfig,
    ProviderType,
    get_opencode_base_url,
    get_opencode_models_url,
)

_TIMEOUT = 10.0
_CATALOG_URL = "https://models.dev/api.json"
_CATALOG_CACHE = Path.home() / ".openlaoke" / "models_catalog.json"
_CATALOG_TTL = 24 * 3600
_catalog_memory: dict | None = None

# ProviderType -> models.dev provider id
_MODELS_DEV_ID = {
    ProviderType.ANTHROPIC: "anthropic",
    ProviderType.OPENAI: "openai",
    ProviderType.DEEPSEEK: "deepseek",
    ProviderType.OLLAMA_CLOUD: "ollama-cloud",
    ProviderType.MINIMAX: "minimax",
    ProviderType.ALIYUN_CODING_PLAN: "alibaba-coding-plan-cn",
    ProviderType.AZURE_OPENAI: "azure",
    ProviderType.GOOGLE: "google",
    ProviderType.GOOGLE_VERTEX: "google-vertex",
    ProviderType.AWS_BEDROCK: "amazon-bedrock",
    ProviderType.XAI: "xai",
    ProviderType.MISTRAL: "mistral",
    ProviderType.GROQ: "groq",
    ProviderType.CEREBRAS: "cerebras",
    ProviderType.COHERE: "cohere",
    ProviderType.DEEPINFRA: "deepinfra",
    ProviderType.TOGETHERAI: "togetherai",
    ProviderType.PERPLEXITY: "perplexity",
    ProviderType.OPENROUTER: "openrouter",
    ProviderType.GITHUB_COPILOT: "github-copilot",
    ProviderType.OPENCODE: "opencode",
}


def _auth_headers(provider: ProviderConfig) -> dict[str, str]:
    api_key = provider.api_key
    if provider.provider_type == ProviderType.OPENCODE:
        api_key = api_key or os.environ.get("OPENCODE_API_KEY", "")
    if api_key:
        return {"Authorization": f"Bearer {api_key}"}
    return {}


async def _get_models_endpoint_details(
    base_url: str, provider: ProviderConfig, timeout: float = _TIMEOUT
) -> tuple[list[str], dict[str, str]]:
    if not base_url:
        return [], {}
    try:
        if provider.provider_type == ProviderType.OPENCODE:
            base_url = get_opencode_base_url(base_url)
            models_url = get_opencode_models_url(base_url)
        else:
            models_url = f"{base_url}/models"
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(models_url, headers=_auth_headers(provider))
    except Exception:
        return [], {}
    if resp.status_code >= 400:
        return [], {}
    try:
        data = resp.json()
    except Exception:
        return [], {}
    items = data.get("data") if isinstance(data, dict) else data
    ids: list[str] = []
    labels: dict[str, str] = {}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        if provider.provider_type == ProviderType.OPENCODE and item.get("type") != "chat":
            continue
        model_id = item.get("id") or item.get("name")
        if not model_id:
            continue
        model_id = str(model_id)
        if model_id not in ids:
            ids.append(model_id)
        label = item.get("name")
        if label and str(label) != model_id:
            labels[model_id] = str(label)
    return ids, labels


async def _get_ollama_tags(base_url: str) -> list[str]:
    if not base_url:
        return []
    host = base_url[:-3] if base_url.endswith("/v1") else base_url
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(f"{host}/api/tags")
    except Exception:
        return []
    if resp.status_code >= 400:
        return []
    try:
        models = resp.json().get("models", [])
    except Exception:
        return []
    return [str(m.get("name")) for m in models if isinstance(m, dict) and m.get("name")]


async def _load_catalog() -> dict:
    """Fetch and cache the models.dev provider catalog."""
    global _catalog_memory
    if _catalog_memory is not None:
        return _catalog_memory

    fresh = (
        _CATALOG_CACHE.exists() and (time.time() - _CATALOG_CACHE.stat().st_mtime) < _CATALOG_TTL
    )
    if fresh:
        try:
            _catalog_memory = json.loads(_CATALOG_CACHE.read_text(encoding="utf-8"))
            return _catalog_memory
        except Exception:
            pass

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(_CATALOG_URL)
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
        _CATALOG_CACHE.parent.mkdir(parents=True, exist_ok=True)
        _CATALOG_CACHE.write_text(json.dumps(data), encoding="utf-8")
        _catalog_memory = data
        return data
    except Exception:
        if _CATALOG_CACHE.exists():
            try:
                _catalog_memory = json.loads(_CATALOG_CACHE.read_text(encoding="utf-8"))
                return _catalog_memory
            except Exception:
                pass
        _catalog_memory = {}
        return {}


async def _catalog_models(provider: ProviderConfig) -> list[str]:
    provider_id = _MODELS_DEV_ID.get(provider.provider_type)
    if not provider_id:
        return []
    catalog = await _load_catalog()
    entry = catalog.get(provider_id) or {}
    return list((entry.get("models") or {}).keys())


async def discover_model_details(
    provider: ProviderConfig, *, timeout: float = _TIMEOUT, use_catalog: bool = True
) -> tuple[list[str], dict[str, str]]:
    """Return model ids and display names, preferring the live endpoint."""
    base_url = (
        get_opencode_base_url(provider.base_url)
        if provider.provider_type == ProviderType.OPENCODE
        else (provider.base_url or "").rstrip("/")
    )
    live, labels = await _get_models_endpoint_details(base_url, provider, timeout)
    if not live and provider.is_local:
        live = await _get_ollama_tags(base_url)
    if live:
        return list(dict.fromkeys(live)), labels
    if provider.provider_type == ProviderType.OPENCODE:
        return [], labels
    if not use_catalog:
        return [], labels
    catalog = await _catalog_models(provider)
    return list(dict.fromkeys(catalog)), {}


async def discover_models(provider: ProviderConfig) -> list[str]:
    """Return the live (or catalog fallback) model list, or [] on failure."""
    ids, _ = await discover_model_details(provider)
    return ids


def _model_id_candidates(model_id: str) -> list[str]:
    """Candidate catalog keys for a model id across provider naming styles."""
    base = model_id.split("/")[-1]
    candidates: list[str] = []
    for raw in (model_id, base):
        for variant in (raw, raw.replace(":", "-"), raw.replace("-", ":", 1)):
            if variant.endswith(":latest"):
                variant = variant[: -len(":latest")]
            if variant and variant not in candidates:
                candidates.append(variant)
    return candidates


async def get_context_limit(provider: ProviderConfig, model_id: str) -> int | None:
    """Return the model's real context window (tokens) from the models.dev catalog.

    The catalog stores this under ``limit.context``. Returns None when unknown,
    so callers can fall back to a size-based estimate.
    """
    provider_id = _MODELS_DEV_ID.get(provider.provider_type)
    if not provider_id or not model_id:
        return None
    catalog = await _load_catalog()
    models = (catalog.get(provider_id) or {}).get("models") or {}
    for key in _model_id_candidates(model_id):
        entry = models.get(key)
        if not entry:
            continue
        limit = (entry.get("limit") or {}).get("context")
        if isinstance(limit, int) and limit > 0:
            return limit
    return None


def _url_is_local(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower() if url else ""
    return host in ("localhost", "127.0.0.1", "0.0.0.0", "::1", "host.docker.internal")


async def _local_runtime_context(base_url: str, model_id: str) -> int | None:
    """Ask a local Ollama server for the context window it actually serves."""
    if not base_url:
        return None
    host = base_url.rstrip("/")
    if host.endswith("/v1"):
        host = host[:-3]
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            resp = await client.get(f"{host}/api/ps")
        if resp.status_code >= 400:
            return None
        models = resp.json().get("models") or []
    except Exception:
        return None
    for entry in models:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or entry.get("model") or "")
        if name == model_id or name.split(":")[0] == model_id.split(":")[0]:
            ctx = entry.get("context_length")
            if isinstance(ctx, int) and ctx > 0:
                return ctx
    return None


# Conservative window for a local server whose real num_ctx is unknown.
_DEFAULT_LOCAL_CONTEXT = 8192


async def get_effective_context_limit(provider: ProviderConfig, model_id: str) -> int | None:
    """Context window to budget against.

    Cloud models use the catalog value. Local servers serve a far smaller window
    than the model's theoretical maximum — Ollama commonly runs 16k against a
    catalogued 256k — so trusting the catalog there disables pruning entirely
    and prefills slow to a crawl. Prefer the runtime value, then a conservative
    default.
    """
    catalog = await get_context_limit(provider, model_id)
    base = provider.base_url or ""
    if not (provider.is_local or _url_is_local(base)):
        return catalog
    runtime = await _local_runtime_context(base, model_id)
    if runtime:
        return min(catalog, runtime) if catalog else runtime
    return min(catalog, _DEFAULT_LOCAL_CONTEXT) if catalog else _DEFAULT_LOCAL_CONTEXT
