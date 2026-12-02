"""Calls to the other services. Their errors never reach the client unfiltered."""

import logging
from collections.abc import AsyncIterator, Mapping
from typing import Any

import httpx2
from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse

from src.middleware import Metrics

log = logging.getLogger("gateway")

# Client errors that make sense to the user. Everything else is our fault: 502
PASSED_THROUGH = frozenset({400, 404, 409, 422})
CRITIC_TIMEOUT = 10.0
Params = Mapping[str, str | int]


def relay(response: httpx2.Response) -> Response:
    return Response(response.content, response.status_code, media_type="application/json")


class Upstream:
    def __init__(
        self, client: httpx2.AsyncClient, urls: Mapping[str, str], metrics: Metrics
    ) -> None:
        self.client = client
        self.urls = urls
        self.metrics = metrics

    async def call(
        self,
        service: str,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Params | None = None,
        timeout: float | None = None,
        also_pass: frozenset[int] = frozenset(),
    ) -> httpx2.Response:
        """A successful answer, or the HTTPException the client should get."""
        try:
            response = await self.client.request(
                method,
                f"{self.urls[service]}{path}",
                json=json,
                params=params,
                timeout=httpx2.USE_CLIENT_DEFAULT if timeout is None else timeout,
            )
        except httpx2.HTTPError as error:
            raise self._failed(service, type(error).__name__) from error
        if not response.is_success:
            raise self._error(service, response, also_pass)
        return response

    async def screen(self, text: str, short: bool = False) -> str:
        """The input rail of M12. Returns the redacted text and fails closed.

        `short` is for a niche, title or answer, which may be a word or two. Injection, harm and
        private data are checked either way."""
        try:
            response = await self.client.post(
                f"{self.urls['critic']}/input",
                json={"text": text, "short": short},
                timeout=CRITIC_TIMEOUT,
            )
            response.raise_for_status()
            answer = response.json()
            allowed, cleaned = answer["allowed"], answer["text"]
            reasons = [str(reason) for reason in answer.get("reasons", [])]
            if not isinstance(allowed, bool) or not isinstance(cleaned, str):
                raise ValueError("unexpected answer")
        except (httpx2.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            log.error("input check failed: %s", type(error).__name__)
            self.metrics.events["upstream_errors"] += 1
            raise HTTPException(503, "input check unavailable, try again later") from error
        if not allowed:
            self.metrics.events["input_rejected"] += 1
            raise HTTPException(422, f"input rejected: {'; '.join(reasons) or 'not allowed'}")
        return cleaned

    async def events(self, service: str, path: str, params: Params) -> StreamingResponse:
        """Forward a server sent event stream chunk by chunk."""
        request = self.client.build_request(
            "GET",
            f"{self.urls[service]}{path}",
            params=params,
            headers={"Accept": "text/event-stream"},
            # A run can be silent for a long time while a model works
            timeout=httpx2.Timeout(10.0, read=None),
        )
        try:
            response = await self.client.send(request, stream=True)
            if response.status_code != 200:
                await response.aread()
                await response.aclose()
                raise self._error(service, response)
        except httpx2.HTTPError as error:
            raise self._failed(service, type(error).__name__) from error

        async def forward() -> AsyncIterator[bytes]:
            try:
                async for chunk in response.aiter_bytes():
                    yield chunk
            except httpx2.HTTPError as error:
                # Headers are already sent: ending the stream lets the client reconnect
                log.warning("event stream from %s broke: %s", service, type(error).__name__)
            finally:
                await response.aclose()

        return StreamingResponse(
            forward(),
            media_type="text/event-stream",
            # Stops nginx (and the ingress) from buffering the stream
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    def _error(
        self, service: str, response: httpx2.Response, also_pass: frozenset[int] = frozenset()
    ) -> HTTPException:
        if response.status_code not in PASSED_THROUGH | also_pass:
            return self._failed(service, f"status {response.status_code}")
        try:
            detail = response.json()["detail"]
        except (ValueError, KeyError, TypeError):
            detail = "request failed"
        return HTTPException(response.status_code, detail)

    def _failed(self, service: str, problem: str) -> HTTPException:
        self.metrics.events["upstream_errors"] += 1
        log.error("%s failed: %s", service, problem)
        return HTTPException(502, f"{service} unavailable")
