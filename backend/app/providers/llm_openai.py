"""OpenAI-compatible chat-completions provider.

Works with any server implementing ``POST {base_url}/chat/completions``:
OpenAI, Azure-compatible gateways, OpenRouter, Groq, Together, or a local
Ollama / LM Studio server. Configured only through environment variables.
"""

from __future__ import annotations

import httpx

from app.providers.llm_base import LLMError, LLMProvider


class OpenAICompatibleProvider(LLMProvider):
    name = "openai-compatible"

    def __init__(self, api_key: str, base_url: str, model: str, timeout: float = 45.0, temperature: float = 0.1):
        super().__init__()
        self._api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self._json_mode_supported = True

    @property
    def available(self) -> bool:
        return bool(self._api_key)

    def _post(self, payload: dict) -> httpx.Response:
        return httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=self.timeout,
        )

    def _complete(self, system: str, user: str, json_mode: bool) -> str:
        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if json_mode and self._json_mode_supported:
            payload["response_format"] = {"type": "json_object"}
        response = self._post(payload)
        if response.status_code == 400 and "response_format" in payload:
            # Some compatible servers do not support JSON mode; retry without it.
            self._json_mode_supported = False
            payload.pop("response_format")
            response = self._post(payload)
        if response.status_code >= 400:
            raise LLMError(f"LLM API returned HTTP {response.status_code}: {response.text[:300]}")
        try:
            return response.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"Unexpected LLM API response format: {response.text[:300]}") from exc
