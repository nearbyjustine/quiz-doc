import os
from langchain_core.language_models import BaseLanguageModel

# Ordered fallback list of free OpenRouter models.
# The first model that responds without a 404/402/429/500 will be used.
_FREE_MODEL_FALLBACKS = [
    "openai/gpt-5-nano"
]

# Module-level cache so the probe only runs once per process.
_cached_llm: BaseLanguageModel | None = None


def reset_llm_cache() -> None:
    """Force the next get_llm() call to re-probe the fallback list."""
    global _cached_llm
    print("[llm_factory] cache cleared — will re-probe on next call", flush=True)
    _cached_llm = None


def _make_openrouter_llm(model: str):
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=model,
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url="https://openrouter.ai/api/v1",
        default_headers={
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", ""),
            "X-Title": os.getenv("OPENROUTER_APP_NAME", "quiz-doc"),
        },
    )


def get_llm() -> BaseLanguageModel:
    """Return an LLM instance based on the LLM_PROVIDER env variable."""
    global _cached_llm

    provider = os.getenv("LLM_PROVIDER", "openrouter").lower()

    if provider == "openrouter":
        # Return cached instance if already resolved.
        if _cached_llm is not None:
            return _cached_llm

        # If an explicit model is set in .env, use it directly (no fallback).
        explicit = os.getenv("OPENROUTER_MODEL", "").strip().lstrip("#").strip()
        if explicit:
            _cached_llm = _make_openrouter_llm(explicit)
            return _cached_llm

        # Otherwise probe the fallback list once and cache the winner.
        import openai as _oai
        last_err: Exception | None = None
        for model in _FREE_MODEL_FALLBACKS:
            llm = _make_openrouter_llm(model)
            try:
                # Minimal probe: ask for 1 token to verify the endpoint is up.
                llm.invoke("ping", config={"max_tokens": 1})
                print(f"[llm_factory] Using model: {model}")
                _cached_llm = llm
                return _cached_llm
            except (_oai.NotFoundError, _oai.InternalServerError, _oai.RateLimitError, _oai.APIStatusError) as e:
                last_err = e
                continue
        raise RuntimeError(
            f"All free OpenRouter models are currently unavailable. "
            f"Set OPENROUTER_MODEL in .env to a specific model. Last error: {last_err}"
        )

    elif provider == "openai":
        from langchain_openai import ChatOpenAI
        model = os.getenv("OPENAI_MODEL", "gpt-4o")
        return ChatOpenAI(model=model, api_key=os.getenv("OPENAI_API_KEY"))

    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        model = os.getenv("ANTHROPIC_MODEL", "claude-3-haiku-20240307")
        return ChatAnthropic(model=model, api_key=os.getenv("ANTHROPIC_API_KEY"))

    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER: {provider!r}. Must be 'openrouter', 'openai', or 'anthropic'."
        )
