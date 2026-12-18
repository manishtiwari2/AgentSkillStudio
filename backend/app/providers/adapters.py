"""Provider adapters using plain HTTP via httpx (no heavyweight SDK lock-in)."""
from __future__ import annotations
import os, time
import httpx
from app.providers.base import ProviderAdapter, ProviderRequest, ProviderResponse, ProviderError, estimate_tokens

class OpenAIAdapter(ProviderAdapter):
    name = "openai"
    def __init__(self, api_key: str | None = None): self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
    def is_available(self): return bool(self.api_key), "OPENAI_API_KEY is required" if not self.api_key else "configured"
    def default_model(self): return "gpt-4o-mini"
    async def generate(self, request):
        if not self.api_key: raise ProviderError("OpenAI API key is not configured")
        t=time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=90) as c:
                r=await c.post("https://api.openai.com/v1/chat/completions",headers={"Authorization":f"Bearer {self.api_key}"},json={"model":request.model or self.default_model(),"messages":[{"role":"user","content":request.prompt}],"max_tokens":request.max_tokens,"temperature":request.temperature})
                r.raise_for_status(); d=r.json()
            u=d.get("usage",{}); text=d["choices"][0]["message"]["content"] or ""
            return ProviderResponse(text,d["model"],u.get("prompt_tokens",estimate_tokens(request.prompt)),u.get("completion_tokens",estimate_tokens(text)),0.0,int((time.perf_counter()-t)*1000),self.name)
        except httpx.HTTPError as e: raise ProviderError(f"OpenAI request failed: {e}") from e

class AnthropicAdapter(ProviderAdapter):
    name = "anthropic"
    def __init__(self, api_key: str | None = None): self.api_key=api_key or os.getenv("ANTHROPIC_API_KEY","")
    def is_available(self): return bool(self.api_key), "ANTHROPIC_API_KEY is required" if not self.api_key else "configured"
    def default_model(self): return "claude-3-5-haiku-latest"
    async def generate(self, request):
        if not self.api_key: raise ProviderError("Anthropic API key is not configured")
        t=time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=90) as c:
                r=await c.post("https://api.anthropic.com/v1/messages",headers={"x-api-key":self.api_key,"anthropic-version":"2023-06-01"},json={"model":request.model or self.default_model(),"max_tokens":request.max_tokens,"temperature":request.temperature,"messages":[{"role":"user","content":request.prompt}]})
                r.raise_for_status(); d=r.json()
            text="".join(x.get("text","") for x in d.get("content",[]) if x.get("type")=="text"); u=d.get("usage",{})
            return ProviderResponse(text,d.get("model",request.model),u.get("input_tokens",estimate_tokens(request.prompt)),u.get("output_tokens",estimate_tokens(text)),0.0,int((time.perf_counter()-t)*1000),self.name)
        except httpx.HTTPError as e: raise ProviderError(f"Anthropic request failed: {e}") from e

class GeminiAdapter(ProviderAdapter):
    name="gemini"
    def __init__(self, api_key: str | None=None): self.api_key=api_key or os.getenv("GEMINI_API_KEY","")
    def is_available(self): return bool(self.api_key), "GEMINI_API_KEY is required" if not self.api_key else "configured"
    def default_model(self): return "gemini-1.5-flash"
    async def generate(self, request):
        if not self.api_key: raise ProviderError("Gemini API key is not configured")
        t=time.perf_counter(); model=request.model or self.default_model()
        try:
            async with httpx.AsyncClient(timeout=90) as c:
                r=await c.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",headers={"x-goog-api-key":self.api_key},json={"contents":[{"parts":[{"text":request.prompt}]}],"generationConfig":{"maxOutputTokens":request.max_tokens,"temperature":request.temperature}})
                r.raise_for_status(); d=r.json()
            text="".join(p.get("text","") for p in d["candidates"][0]["content"]["parts"]); u=d.get("usageMetadata",{})
            return ProviderResponse(text,model,u.get("promptTokenCount",estimate_tokens(request.prompt)),u.get("candidatesTokenCount",estimate_tokens(text)),0.0,int((time.perf_counter()-t)*1000),self.name)
        except httpx.HTTPError as e: raise ProviderError(f"Gemini request failed: {e}") from e

class OllamaAdapter(ProviderAdapter):
    name="ollama"
    def __init__(self, base_url: str | None=None): self.base_url=(base_url or os.getenv("OLLAMA_BASE_URL","http://localhost:11434")).rstrip("/")
    def default_model(self): return "qwen2.5-coder:7b"
    async def is_available(self):
        try:
            async with httpx.AsyncClient(timeout=2) as c: r=await c.get(self.base_url+"/api/tags"); r.raise_for_status(); return True,"Ollama reachable"
        except httpx.HTTPError: return False,"Ollama server is not reachable"
    async def generate(self, request):
        t=time.perf_counter(); model=request.model or self.default_model()
        try:
            async with httpx.AsyncClient(timeout=120) as c:
                r=await c.post(self.base_url+"/api/generate",json={"model":model,"prompt":request.prompt,"stream":False,"options":{"temperature":request.temperature,"num_predict":request.max_tokens}}); r.raise_for_status(); d=r.json()
            text=d.get("response",""); return ProviderResponse(text,model,d.get("prompt_eval_count",estimate_tokens(request.prompt)),d.get("eval_count",estimate_tokens(text)),0.0,int((time.perf_counter()-t)*1000),self.name)
        except httpx.HTTPError as e: raise ProviderError(f"Ollama request failed: {e}") from e
