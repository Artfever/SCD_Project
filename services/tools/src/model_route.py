"""The one hosted model, reached through M5 so that no other service needs the internet.

The scorer sends an OpenAI style chat request. Only the configured address and model are called,
and the API key is held here.
"""

from typing import Any, Literal

import httpx2
from pydantic import BaseModel, Field

from src.limits import RateLimiter

MAX_PROMPT_CHARS = 100_000
MAX_TOKENS = 4096


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    """The fields that are forwarded. Anything else in a request is dropped."""

    model: str = ""
    messages: list[Message] = Field(min_length=1, max_length=20)
    temperature: float = Field(default=0.0, ge=0, le=2)
    max_tokens: int = Field(default=MAX_TOKENS, ge=1, le=MAX_TOKENS)
    response_format: dict[str, Any] | None = None


class RouteError(Exception):
    """The hosted model cannot be used. `status` is what the caller receives."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status


class ModelRoute:
    def __init__(
        self,
        client: httpx2.AsyncClient,
        url: str | None,
        model: str | None,
        api_key: str | None,
        limiter: RateLimiter,
    ) -> None:
        self.client = client
        self.url = url.rstrip("/") if url else None
        self.model = model
        self.api_key = api_key
        self.limiter = limiter

    async def chat(self, request: ChatRequest) -> dict[str, Any]:
        if not (self.url and self.model and self.api_key):
            raise RouteError(503, "no hosted model is configured")
        if not self.url.startswith("https://"):
            raise RouteError(503, "the hosted model address must use https")
        if sum(len(message.content) for message in request.messages) > MAX_PROMPT_CHARS:
            raise RouteError(413, "the prompt is too long")
        body = request.model_dump(exclude_none=True) | {"model": self.model}
        await self.limiter.wait(httpx2.URL(self.url).host)
        try:
            response = await self.client.post(
                f"{self.url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=body,
            )
        except httpx2.HTTPError as error:
            raise RouteError(502, f"hosted model unreachable ({type(error).__name__})") from error
        if response.status_code == 429:
            raise RouteError(429, "hosted model rate limit reached")
        if response.status_code != 200:
            # The body is not passed on: it can repeat parts of the request
            raise RouteError(502, f"hosted model answered {response.status_code}")
        try:
            answer = response.json()
            choices = answer["choices"]
        except (ValueError, KeyError, TypeError) as error:
            raise RouteError(502, "hosted model sent an unusable answer") from error
        return {"model": self.model, "choices": choices, "usage": answer.get("usage", {})}
