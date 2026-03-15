import os
from langchain_core.language_models import BaseLanguageModel


def get_llm() -> BaseLanguageModel:
    """Return an LLM instance based on the LLM_PROVIDER env variable."""
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()

    if provider == "ollama":
        model = os.getenv("OLLAMA_MODEL", "mistral")
        try:
            from langchain_ollama import OllamaLLM
            return OllamaLLM(model=model)
        except ImportError:
            from langchain_community.llms import Ollama
            return Ollama(model=model)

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
            f"Unknown LLM_PROVIDER: {provider!r}. Must be 'ollama', 'openai', or 'anthropic'."
        )
