from app.providers.mock import MockProvider
from app.providers.adapters import OpenAIAdapter, AnthropicAdapter, GeminiAdapter, OllamaAdapter

PROVIDERS = {"mock": MockProvider, "openai": OpenAIAdapter, "anthropic": AnthropicAdapter, "gemini": GeminiAdapter, "ollama": OllamaAdapter}

def get_provider(name: str):
    try: return PROVIDERS[name.lower()]()
    except KeyError as exc: raise ValueError(f"Unknown provider {name!r}; choose from {', '.join(PROVIDERS)}") from exc
