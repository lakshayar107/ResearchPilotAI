"""LLM provider abstraction.

The rest of the system depends only on ``LLMProvider``; concrete providers
(OpenAI-compatible HTTP API, test doubles) are swappable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class LLMError(Exception):
    pass


class LLMProvider(ABC):
    name: str = "base"
    model: str = ""

    def __init__(self) -> None:
        self.last_error: str | None = None
        self.last_ok: bool | None = None

    @property
    @abstractmethod
    def available(self) -> bool:
        """True if the provider is configured and may be called."""

    @abstractmethod
    def _complete(self, system: str, user: str, json_mode: bool) -> str: ...

    def complete(self, system: str, user: str, json_mode: bool = True) -> str:
        if not self.available:
            raise LLMError("LLM provider is not configured")
        try:
            text = self._complete(system, user, json_mode)
        except LLMError as exc:
            self.last_ok, self.last_error = False, str(exc)
            raise
        except Exception as exc:
            self.last_ok, self.last_error = False, f"{type(exc).__name__}: {exc}"
            raise LLMError(self.last_error) from exc
        self.last_ok, self.last_error = True, None
        return text

    def status(self) -> dict:
        if not self.available:
            state = "fallback"
        elif self.last_ok is False:
            state = "error"
        elif self.last_ok:
            state = "connected"
        else:
            state = "configured"
        return {"state": state, "provider": self.name, "model": self.model if self.available else None, "last_error": self.last_error}


class NullLLMProvider(LLMProvider):
    """Used when no API key is configured: the app runs in retrieval-only mode."""

    name = "none"

    @property
    def available(self) -> bool:
        return False

    def _complete(self, system: str, user: str, json_mode: bool) -> str:  # pragma: no cover
        raise LLMError("LLM provider is not configured")
