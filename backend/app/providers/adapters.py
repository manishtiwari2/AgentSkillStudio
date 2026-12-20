"""Provider adapters using plain HTTP via httpx (no heavyweight SDK lock-in)."""
from __future__ import annotations

import math
import os
import time

import httpx

from app.providers.base import (
    ProviderAdapter, ProviderError, ProviderRequest, ProviderResponse, estimate_tokens,
)
from app.providers.pricing import configured_rates


class _HTTPAdapter(ProviderAdapter):
    timeout = 90
    usage_keys: tuple[str, str]
    model_key = "model"

    def _request(self, request: ProviderRequest, model: str) -> tuple[str, dict, dict]:
        raise NotImplementedError

    def _parse(self, data: dict) -> tuple[str, dict]:
        raise NotImplementedError

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        requested = request.model or self.default_model()
        url, headers, body = self._request(request, requested)
        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers=headers, json=body)
                response.raise_for_status()
        except httpx.TimeoutException:
            raise ProviderError("Provider request timed out") from None
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"Provider returned HTTP {exc.response.status_code}") from None
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            raise ProviderError("Provider request failed") from None

        try:
            data = response.json()
            model = data.get(self.model_key, requested)
            text, usage = self._parse(data)
            if not isinstance(text, str) or not text.strip():
                raise ValueError
            if not isinstance(model, str) or not model.strip() or len(model) > 120:
                raise ValueError
            inputs, outputs = (usage.get(key) for key in self.usage_keys)
            for count in (inputs, outputs):
                if count is not None and (type(count) is not int or not 0 <= count <= 2**31 - 1):
                    raise ValueError
        except (KeyError, IndexError, RecursionError, AttributeError, TypeError, ValueError):
            raise ProviderError("Invalid provider response") from None

        rates = configured_rates(self.name, model)
        cost = None
        if rates is not None and inputs is not None and outputs is not None:
            estimate = (inputs * rates["input"] + outputs * rates["output"]) / 1_000_000
            if math.isfinite(estimate):
                cost = estimate
        return ProviderResponse(
            text=text, model=model, provider=self.name,
            input_tokens=inputs if inputs is not None else estimate_tokens(request.prompt),
            output_tokens=outputs if outputs is not None else estimate_tokens(text),
            estimated_cost_usd=cost, rates_per_million=rates,
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


class _KeyAdapter(_HTTPAdapter):
    def __init__(self, api_key: str | None = None):
        self.key_name = f"{self.name.upper()}_API_KEY"
        self.api_key = api_key or os.getenv(self.key_name, "")

    def is_available(self):
        return bool(self.api_key), "configured" if self.api_key else f"{self.key_name} is required"

    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        if not self.api_key:
            raise ProviderError(f"{self.key_name} is required")
        return await super().generate(request)


def _messages(request: ProviderRequest, model: str) -> dict:
    return {"model": model, "messages": [{"role": "user", "content": request.prompt}],
            "max_tokens": request.max_tokens, "temperature": request.temperature}


class OpenAIAdapter(_KeyAdapter):
    name = "openai"
    usage_keys = ("prompt_tokens", "completion_tokens")

    def default_model(self):
        return "gpt-4o-mini"

    def _request(self, request, model):
        headers = {"Authorization": f"Bearer {self.api_key}"}
        return "https://api.openai.com/v1/chat/completions", headers, _messages(request, model)

    def _parse(self, data):
        return data["choices"][0]["message"]["content"], data.get("usage", {})


class AnthropicAdapter(_KeyAdapter):
    name = "anthropic"
    usage_keys = ("input_tokens", "output_tokens")

    def default_model(self):
        return "claude-3-5-haiku-latest"

    def _request(self, request, model):
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        return "https://api.anthropic.com/v1/messages", headers, _messages(request, model)

    def _parse(self, data):
        text = "".join(block["text"] for block in data["content"] if block["type"] == "text")
        return text, data.get("usage", {})


class GeminiAdapter(_KeyAdapter):
    name = "gemini"
    model_key = "modelVersion"
    usage_keys = ("promptTokenCount", "candidatesTokenCount")

    def default_model(self):
        return "gemini-1.5-flash"

    def _request(self, request, model):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {"contents": [{"parts": [{"text": request.prompt}]}],
                "generationConfig": {"maxOutputTokens": request.max_tokens, "temperature": request.temperature}}
        return url, {"x-goog-api-key": self.api_key}, body

    def _parse(self, data):
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts), data.get("usageMetadata", {})


class OllamaAdapter(_HTTPAdapter):
    name = "ollama"
    timeout = 120
    usage_keys = ("prompt_eval_count", "eval_count")

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")

    def default_model(self):
        return "qwen2.5-coder:7b"

    async def is_available(self):
        try:
            async with httpx.AsyncClient(timeout=2) as client:
                response = await client.get(self.base_url + "/api/tags")
                response.raise_for_status()
                return True, "Ollama reachable"
        except (httpx.HTTPError, httpx.InvalidURL):
            return False, "Ollama server is not reachable"

    def _request(self, request, model):
        body = {"model": model, "prompt": request.prompt, "stream": False,
                "options": {"temperature": request.temperature, "num_predict": request.max_tokens}}
        return self.base_url + "/api/generate", {}, body

    def _parse(self, data):
        return data["response"], data
