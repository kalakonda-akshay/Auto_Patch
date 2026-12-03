import json
import re
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5-coder:7b"
CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class LLMOutputError(RuntimeError):
    """Raised when the LLM fails to return valid structured output after retries."""


class OllamaClient:
    """Local Ollama client with Pydantic-validated structured JSON output."""

    def __init__(
        self,
        base_url: str = DEFAULT_OLLAMA_URL,
        model: str = DEFAULT_MODEL,
        timeout_seconds: float = 60.0,
        allow_cloud_fallback: bool = False,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.allow_cloud_fallback = allow_cloud_fallback
        self._http_client = http_client

    def _strip_fences(self, raw: str) -> str:
        return CODE_FENCE_RE.sub("", raw).strip()

    def _post_chat(self, messages: list[dict[str, str]], schema: type[T]) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": schema.model_json_schema(),
            "options": {"temperature": 0.1},
        }
        if self._http_client is not None:
            resp = self._http_client.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout_seconds,
            )
            resp.raise_for_status()
            return resp.json()["message"]["content"]

        with httpx.Client(timeout=self.timeout_seconds) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            return resp.json()["message"]["content"]

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        max_retries: int = 3,
    ) -> T:
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        last_error = "No attempts made"

        for attempt in range(1, max_retries + 1):
            try:
                raw_content = self._post_chat(messages, schema)
                cleaned = self._strip_fences(raw_content)
                return schema.model_validate_json(cleaned)
            except (ValidationError, json.JSONDecodeError, KeyError) as exc:
                last_error = f"Attempt {attempt} invalid JSON/schema: {exc}"
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"Your previous output was invalid ({exc}). "
                            "Return ONLY valid JSON matching the required schema."
                        ),
                    }
                )
            except httpx.TimeoutException as exc:
                last_error = f"Attempt {attempt} timed out: {exc}"
            except httpx.HTTPError as exc:
                last_error = f"Attempt {attempt} HTTP error: {exc}"

        raise LLMOutputError(last_error)
