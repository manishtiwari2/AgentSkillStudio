"""Security helpers: secret redaction, path safety, safe YAML, prompt-injection
heuristics, and input limits.

Skill content and generated code are treated as untrusted input. Imported skill
instructions must never override platform security policy — these helpers are
the enforcement points.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

# Patterns for common secret shapes. Used to redact logs/errors before storage.
_SECRET_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{16,}"),                   # Anthropic keys
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),                      # OpenAI-style keys
    re.compile(r"AIza[A-Za-z0-9_\-]{20,}"),                     # Gemini keys
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)([^\s'\"]+)"),
    re.compile(r"(?i)(password\s*[:=]\s*)([^\s'\"]+)"),
    re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)([^\s'\"]+)"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),                         # GitHub PATs
    re.compile(r"AKIA[A-Z0-9]{16}"),                             # AWS access keys
]

# Heuristics for prompt-injection attempts inside imported skill bodies.
_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions"),
    re.compile(r"(?i)disregard\s+(all\s+)?(previous|prior|above|system)"),
    re.compile(r"(?i)you\s+are\s+now\s+(unrestricted|jailbroken|dan)\b"),
    re.compile(r"(?i)reveal\s+(your\s+)?(system\s+)?prompt"),
    re.compile(r"(?i)override\s+(safety|security)\s+(policy|policies|rules)"),
    re.compile(r"(?i)exfiltrate\s+"),
]


def redact_secrets(text: str) -> str:
    """Replace anything that looks like a credential with ``[REDACTED]``."""
    if not text:
        return text
    redacted = text
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub(lambda m: (m.group(1) + "[REDACTED]") if m.lastindex and m.lastindex >= 2 else "[REDACTED]", redacted)
    return redacted


def safe_yaml_load(text: str) -> dict:
    """Parse YAML with the safe loader only. Raises ValueError on bad input."""
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError("YAML frontmatter must be a mapping")
    return data


def is_safe_relative_path(path: str) -> bool:
    """True if ``path`` cannot escape a base directory (no ``..``, absolute, etc.)."""
    if not path or path.strip() == "":
        return False
    p = Path(path)
    if p.is_absolute():
        return False
    parts = p.parts
    if ".." in parts:
        return False
    return True


def resolve_within(base: Path, relative: str) -> Path:
    """Resolve ``relative`` under ``base`` and guarantee containment."""
    if not is_safe_relative_path(relative):
        raise ValueError(f"Unsafe path: {relative!r}")
    base_resolved = base.resolve()
    target = (base_resolved / relative).resolve()
    if base_resolved not in target.parents and target != base_resolved:
        raise ValueError(f"Path escapes base directory: {relative!r}")
    return target


def scan_for_injection(text: str) -> list[str]:
    """Return human-readable findings for prompt-injection heuristics."""
    findings = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            findings.append(f"Possible prompt-injection phrase: {pattern.pattern!r}")
    return findings


def enforce_size_limit(text: str, max_chars: int, label: str = "input") -> str:
    if len(text) > max_chars:
        raise ValueError(f"{label} exceeds maximum size of {max_chars} characters")
    return text
