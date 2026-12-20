"""Provider-agnostic LLM adapter interface.

Different providers have different tool-calling capabilities; this interface
deliberately exposes only the common denominator (text generation with usage
accounting). Tool use is executed by AgentSkill Studio's sandbox, not by the model.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ProviderRequest:
    prompt: str
    model: str = ""
    max_tokens: int = 4096
    temperature: float = 0.2
    task_slug: str = ""          # set for benchmark tasks (mock provider)
    skill_assisted: bool = False  # set for benchmark runs (mock provider)


@dataclass
class ProviderResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float | None
    latency_ms: int
    provider: str
    rates_per_million: dict[str, float] | None = None


class ProviderError(Exception):
    pass


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token) used when a provider doesn't
    report usage (e.g. the mock provider)."""
    return max(1, len(text) // 4)


class ProviderAdapter(ABC):
    name: str = "base"

    @abstractmethod
    async def generate(self, request: ProviderRequest) -> ProviderResponse:
        raise NotImplementedError

    def is_available(self) -> tuple[bool, str]:
        return True, "ok"

    def default_model(self) -> str:
        return ""
