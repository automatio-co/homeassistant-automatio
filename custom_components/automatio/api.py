"""A small client for the Automatio API."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote
import uuid

import aiohttp

BASE_URL = "https://automatio.ai/api/v1"
TIMEOUT = aiohttp.ClientTimeout(total=90)
MAX_TRIES = 3
POLL_SECONDS = 4


class AutomatioError(Exception):
    """A refused or failed call. The text says what to do about it."""


class AutomatioAuthError(AutomatioError):
    """The API key is wrong or was removed."""


def _refusal(status: int, body: dict[str, Any]) -> AutomatioError:
    said = body.get("error")
    remedy = body.get("remedy")
    remedy = remedy if isinstance(remedy, dict) else {}
    parts = [said if isinstance(said, str) else "The call was refused."]
    parts += [remedy[k] for k in ("action", "url") if isinstance(remedy.get(k), str)]
    kind = AutomatioAuthError if status == 401 else AutomatioError
    return kind(f"Automatio ({status}): {' '.join(parts)}")


class AutomatioClient:
    """The calls of one API key."""

    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        """Keep the session and the key."""
        self._session = session
        self._headers = {"Authorization": f"Bearer {api_key.strip()}", "Accept": "application/json"}

    async def _call(
        self, method: str, path: str, body: dict[str, Any] | None = None, *, repeatable: bool = True
    ) -> dict[str, Any]:
        attempt = 1
        while True:
            wait = float(attempt)
            try:
                # No redirects: the key goes to automatio.ai only.
                async with self._session.request(
                    method, BASE_URL + path, json=body, headers=self._headers, timeout=TIMEOUT, allow_redirects=False
                ) as response:
                    try:
                        answer = await response.json(content_type=None)
                    except ValueError:
                        answer = None
                    answer = answer if isinstance(answer, dict) else {}
                    if 200 <= response.status < 300 and answer:
                        return answer
                    failure: AutomatioError = _refusal(response.status, answer)
                    # A paid call is repeated only when it was refused before it ran.
                    again = response.status == 429 or (response.status >= 500 and repeatable)
                    if response.status == 429:
                        try:
                            wait = min(max(float(response.headers.get("Retry-After", "")), 0.0), 60.0)
                        except ValueError:
                            pass
            except (aiohttp.ClientError, TimeoutError) as error:
                failure = AutomatioError(f"Could not reach Automatio: {type(error).__name__}")
                again = repeatable
            if not again or attempt >= MAX_TRIES:
                raise failure
            await asyncio.sleep(wait)
            attempt += 1

    async def _tool(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        answer = await self._call("POST", f"/tools/{name}", params, repeatable=False)
        data = answer.get("data")
        if answer.get("success") is False or not isinstance(data, dict):
            said = answer.get("error")
            raise AutomatioError(said if isinstance(said, str) else "Automatio returned an answer without data.")
        return data

    async def me(self) -> dict[str, Any]:
        """What the key may do. Free."""
        return await self._call("GET", "/me")

    async def search(self, query: str, country: str | None, language: str | None) -> list[dict[str, Any]]:
        """Search the web."""
        params = {"query": query, "country": country, "language": language}
        data = await self._tool("web_search", {k: v for k, v in params.items() if v})
        results = data.get("results")
        return [r for r in results if isinstance(r, dict)] if isinstance(results, list) else []

    async def read_page(self, url: str) -> dict[str, Any]:
        """Read one page."""
        return await self._tool("web_read_url", {"url": url})

    async def run_task(self, goal: str, max_wait: float) -> dict[str, Any]:
        """Start a task and look at it until it ends, asks something, or the time is over."""
        started = await self._call("POST", "/agent", {"goal": goal, "idempotencyKey": f"homeassistant-{uuid.uuid4()}"})
        job = started.get("jobId")
        if not isinstance(job, str) or not job:
            raise AutomatioError("Automatio returned an answer without a task id.")
        loop = asyncio.get_running_loop()
        end = loop.time() + max_wait
        while True:
            await asyncio.sleep(POLL_SECONDS)
            task = await self._call("GET", f"/agent/{quote(job, safe='')}")
            if task.get("status") != "running" or loop.time() + POLL_SECONDS > end:
                return {**task, "jobId": job}
