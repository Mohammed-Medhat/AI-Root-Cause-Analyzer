"""
llm_router.py — Multi-provider LLM factory (BYOK)

Supports: google (Gemini), openai (GPT), anthropic (Claude)
Falls back to the server's GOOGLE_API_KEY if no key/provider is specified.
"""

import os
from dotenv import load_dotenv
from typing import Optional, Literal

load_dotenv()

ProviderType = Literal["google", "openai", "anthropic"]


def get_llm(
    provider: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    temperature: float = 0.2,
):
    """
    Return an instantiated LangChain chat model based on provider.

    Args:
        provider: "google" | "openai" | "anthropic" (defaults to "google")
        api_key:  User-supplied API key for BYOK. Falls back to server env var.
        model:    Model name override. Defaults to a sensible model per provider.
        temperature: Sampling temperature (0.0 = deterministic).

    Returns:
        A LangChain BaseChatModel instance.
    """
    provider = (provider or "google").lower()

    if provider == "openai":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=model or "gpt-4o",
            temperature=temperature,
            api_key=api_key or os.getenv("OPENAI_API_KEY"),
        )

    elif provider == "anthropic":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(
            model=model or "claude-sonnet-4-5",
            temperature=temperature,
            api_key=api_key or os.getenv("ANTHROPIC_API_KEY"),
        )

    else:  # default: google / gemini
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            model=model or "gemini-2.0-flash",
            temperature=temperature,
            google_api_key=api_key or os.getenv("GOOGLE_API_KEY"),
        )


# Default model name shown in UI per provider
PROVIDER_DEFAULT_MODELS = {
    "google": ["gemini-2.0-flash", "gemini-1.5-pro", "gemini-2.5-pro"],
    "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
    "anthropic": ["claude-sonnet-4-5", "claude-opus-4-5", "claude-haiku-3-5"],
}
