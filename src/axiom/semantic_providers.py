"""Recommended and local provider configurations for Stream A proposals."""
from __future__ import annotations

import os


def recommended_groq_provider(model: str | None = None):
    """Build a qualified strict-schema Groq provider; key loading stays external."""
    from src.axiom.groq_provider import GroqCloudProvider, MODEL_ID

    selected = (
        model
        or os.environ.get("AXIOM_GROQ_MODEL", "").strip()
        or os.environ.get("AXIOM_CPI_MODEL", "").strip()
        or MODEL_ID
    )
    return GroqCloudProvider(
        model=selected,
        stage="explorer",
        response_mode="strict_schema",
        min_interval_seconds=0,
        quota_aware=True,
        fallback_interval_seconds=60,
    )


def local_ollama_provider(model: str, *, timeout: float = 45):
    """Build a configurable local alternative with the frozen discovery settings."""
    from src.discovery.model import Ollama

    if not isinstance(model, str) or not model.strip():
        raise ValueError("An installed local model name is required.")
    think = False if model.split(":", 1)[0].casefold() == "qwen3" else None
    return Ollama(
        model,
        num_ctx=8192,
        num_predict=1024,
        temperature=0,
        seed=719,
        timeout=timeout,
        think=think,
    )
