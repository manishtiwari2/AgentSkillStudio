"""Optional, exact provider/model rates in USD per million tokens."""
import json
import math
import os


def configured_rates(provider: str, model: str) -> dict[str, float] | None:
    try:
        config = json.loads(os.getenv("PROVIDER_PRICING_JSON", "{}"))
        rates = config[provider][model]
        pair = {key: rates[key] for key in ("input", "output")}
        if all(type(rate) in (int, float) and math.isfinite(rate) and rate >= 0
               for rate in pair.values()):
            return {key: float(rate) for key, rate in pair.items()}
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        pass  # Pricing must never discard an otherwise valid generation.
    return None
