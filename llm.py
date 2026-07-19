"""Groq adapter.

The scoring loop takes an `ask(system, user) -> str` callable rather than a
client, so nothing in core/scoring.py depends on a provider. This module builds
that callable, and it is the only file that knows Groq exists.
"""

from __future__ import annotations

# Preference order. The live model list is queried at runtime rather than
# hardcoding a name, because providers rotate their lineups and a hardcoded
# model can start returning 404 without warning.
PREFERRED = [
    "llama-3.3-70b-versatile",
    "openai/gpt-oss-120b",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-20b",
]


def make_client(api_key: str):
    """Create a Groq client. Raises if the key is empty."""
    if not api_key:
        raise ValueError("No API key provided.")
    from groq import Groq
    return Groq(api_key=api_key)


def list_models(client) -> list[str]:
    """Model ids this key can actually use."""
    return [m.id for m in client.models.list().data]


def pick_model(available: list[str]) -> str:
    """Best available model, degrading gracefully."""
    for m in PREFERRED:
        if m in available:
            return m
    chat = [m for m in available
            if not any(x in m for x in ("whisper", "guard", "tts"))]
    return chat[0] if chat else available[0]


def make_ask(client, model: str, temperature: float = 0.1):
    """Build the ask callable the scoring loop expects.

    Temperature is low by default: this is an evaluation task where the same
    proposal should produce the same score twice, not a creative one.
    """
    def ask(system: str, user: str) -> str:
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            max_tokens=1200,
            temperature=temperature,
        )
        return resp.choices[0].message.content
    return ask
