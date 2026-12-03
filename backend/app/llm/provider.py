"""The LLM interface and its Gemini implementation."""

from functools import lru_cache
from typing import Any, Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from pydantic import BaseModel

from app.core.config import get_settings


class LLMNotConfigured(RuntimeError):
    """No API key: /ask can't call the model."""


class LLMProvider(Protocol):
    model_name: str

    def chat_model(self) -> BaseChatModel:
        """The chat model, for tool calling (the agent binds its tools to it)."""
        ...

    def structured(self, schema: type[BaseModel]) -> Runnable[Any, dict[str, Any]]:
        """A runnable answering in `schema`. It returns LangChain's include_raw dict:
        {"raw": AIMessage (with usage_metadata), "parsed": schema | None,
        "parsing_error": Exception | None}."""
        ...


class GeminiProvider:
    def __init__(self, model_name: str, api_key: str, timeout: float) -> None:
        from langchain_google_genai import ChatGoogleGenerativeAI

        self.model_name = model_name
        self._model = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            timeout=timeout,
            # No silent retries: every attempt spends free-tier quota, and the
            # quota guard must count each one.
            max_retries=0,
        )

    def chat_model(self) -> BaseChatModel:
        return self._model

    def structured(self, schema: type[BaseModel]) -> Runnable[Any, dict[str, Any]]:
        # json_schema: Gemini's native structured output, validated by pydantic.
        return self._model.with_structured_output(schema, method="json_schema", include_raw=True)


@lru_cache
def get_provider() -> LLMProvider:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise LLMNotConfigured("GEMINI_API_KEY is not set")
    return GeminiProvider(
        settings.gemini_model, settings.gemini_api_key, settings.gemini_timeout_seconds
    )
