"""LLM provider abstraction. Providers return JSON validated by the caller.

Configured via env: LLM_PROVIDER = anthropic | openai | none, LLM_MODEL, LLM_API_KEY, LLM_BASE_URL.
Uses only the standard library so it has no SDK lock-in.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class LLMUnavailable(RuntimeError):
    pass


class LLMProvider:
    name = "base"

    def complete_json(self, system: str, user: str, schema_hint: dict) -> dict:  # pragma: no cover
        raise NotImplementedError

    def health(self) -> dict:
        return {"provider": self.name, "configured": False}


class NoLLM(LLMProvider):
    name = "none"

    def complete_json(self, system, user, schema_hint):
        raise LLMUnavailable("No LLM provider configured (set LLM_PROVIDER and LLM_API_KEY)")


def _post(url: str, headers: dict, body: dict, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", "user-agent": "BTWMarket/0.8", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("LLM did not return JSON")
    return json.loads(text[start:end + 1])


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.anthropic.com"):
        self.api_key, self.model, self.base_url = api_key, model, base_url.rstrip("/")

    def complete_json(self, system, user, schema_hint):
        body = {
            "model": self.model, "max_tokens": 2000,
            "system": system + "\nRespond with a single JSON object matching this shape: " + json.dumps(schema_hint),
            "messages": [{"role": "user", "content": user}],
        }
        data = _post(f"{self.base_url}/v1/messages", {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}, body)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        return _parse_json(text)

    def health(self):
        return {"provider": self.name, "configured": bool(self.api_key), "model": self.model}


class OpenAICompatibleProvider(LLMProvider):
    """Any OpenAI-compatible endpoint: OpenAI, Groq, Google Gemini, OpenRouter, local Ollama."""
    name = "openai"

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.openai.com/v1", name: str = "openai"):
        self.api_key, self.model, self.base_url, self.name = api_key, model, base_url.rstrip("/"), name

    def complete_json(self, system, user, schema_hint):
        messages = [{"role": "system", "content": system + "\nReply with ONE JSON object only. JSON shape: " + json.dumps(schema_hint, ensure_ascii=False)},
                    {"role": "user", "content": user}]
        body = {"model": self.model, "temperature": 0.1, "response_format": {"type": "json_object"}, "messages": messages}
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            data = _post(f"{self.base_url}/chat/completions", headers, body)
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            body.pop("response_format")  # some models/endpoints don't support JSON mode
            data = _post(f"{self.base_url}/chat/completions", headers, body)
        return _parse_json(data["choices"][0]["message"]["content"])

    def health(self):
        return {"provider": self.name, "configured": bool(self.api_key) or self.name == "ollama", "model": self.model, "base_url": self.base_url}


class FallbackProvider(LLMProvider):
    """Try providers in order; move on when one is rate-limited (429) or down. Free tiers have daily limits."""
    name = "fallback"

    def __init__(self, providers: list[LLMProvider]):
        self.providers = providers

    def complete_json(self, system, user, schema_hint):
        last = None
        for p in self.providers:
            try:
                return p.complete_json(system, user, schema_hint)
            except Exception as e:  # noqa: BLE001 — try the next provider
                last = e
        raise last or LLMUnavailable("No LLM provider available")

    def health(self):
        return {"provider": " -> ".join(p.name for p in self.providers), "configured": True,
                "chain": [p.health() for p in self.providers]}


# Free / low-cost presets (OpenAI-compatible). Model names change over time — override with LLM_MODEL / *_MODEL.
PRESETS = {
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "ollama": ("http://host.docker.internal:11434/v1", "qwen2.5:7b"),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
}


def _build(name: str, key: str, model: str = "", base: str | None = None) -> LLMProvider | None:
    name = name.strip().lower()
    if name == "anthropic":
        return AnthropicProvider(key, model or "claude-sonnet-5-5", base or "https://api.anthropic.com") if key else None
    if name in PRESETS:
        url, default_model = PRESETS[name]
        if not key and name != "ollama":
            return None
        return OpenAICompatibleProvider(key, model or default_model, base or url, name)
    return None


def get_provider() -> LLMProvider:
    """LLM_PROVIDER may be a single name or a comma-separated fallback chain, e.g. "groq,gemini".
    Keys: LLM_API_KEY (single provider) or per-provider GROQ_API_KEY, GEMINI_API_KEY, OPENROUTER_API_KEY,
    OPENAI_API_KEY, ANTHROPIC_API_KEY. Models: LLM_MODEL or GROQ_MODEL, GEMINI_MODEL, ..."""
    names = [n for n in os.getenv("LLM_PROVIDER", "none").lower().split(",") if n.strip() and n.strip() != "none"]
    providers = []
    for n in names:
        n = n.strip()
        key = os.getenv(f"{n.upper()}_API_KEY") or (os.getenv("LLM_API_KEY", "") if len(names) == 1 else "")
        model = os.getenv(f"{n.upper()}_MODEL") or (os.getenv("LLM_MODEL", "") if len(names) == 1 else "")
        base = os.getenv(f"{n.upper()}_BASE_URL") or (os.getenv("LLM_BASE_URL") if len(names) == 1 else None)
        p = _build(n, key, model, base)
        if p:
            providers.append(p)
    if not providers:
        return NoLLM()
    return providers[0] if len(providers) == 1 else FallbackProvider(providers)
