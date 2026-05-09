from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx


class DeepSeekError(RuntimeError):
    pass


class DeepSeekClient:
    def __init__(self, api_key: str, base_url: str, timeout: float = 600.0) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def create_chat_completion(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
        if response.status_code >= 400:
            raise DeepSeekError(_format_error(response))
        return response.json()

    async def stream_chat_completion(self, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any] | str]:
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers={**self._headers(), "Accept": "text/event-stream"},
                json=payload,
            ) as response:
                if response.status_code >= 400:
                    body = await response.aread()
                    raise DeepSeekError(f"DeepSeek HTTP {response.status_code}: {body.decode('utf-8', 'replace')}")
                async for line in response.aiter_lines():
                    line = line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        yield "[DONE]"
                    elif data:
                        yield json.loads(data)


def _format_error(response: httpx.Response) -> str:
    try:
        detail = response.json()
    except Exception:
        detail = response.text
    return f"DeepSeek HTTP {response.status_code}: {detail}"
