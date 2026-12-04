"""The optional language model. It only phrases text; every answer is validated."""

import logging
import time
from collections import Counter
from collections.abc import Callable

import httpx2
from pydantic import BaseModel

from src.models import Call

log = logging.getLogger("ideation")
ATTEMPTS = 2


class Model:
    """An OpenAI compatible chat endpoint (llama.cpp, Ollama or a hosted service)."""

    def __init__(
        self,
        url: str,
        name: str,
        client: httpx2.Client,
        metrics: Counter[str],
        max_tokens: int = 300,
    ) -> None:
        self.max_tokens = max_tokens
        self.url = f"{url.rstrip('/')}/v1/chat/completions"
        self.name = name
        self.client = client
        self.metrics = metrics

    def ask[Answer: BaseModel](
        self,
        agent: str,
        messages: list[dict[str, str]],
        shape: type[Answer],
        accept: Callable[[Answer], bool],
        run_id: str | None = None,
    ) -> tuple[Answer | None, list[Call]]:
        """A valid, accepted answer, or None after one retry so the caller uses its template."""
        calls: list[Call] = []
        for attempt in range(ATTEMPTS):
            started = time.monotonic()
            content, error = "", None
            usage: dict[str, int] = {}
            answer: Answer | None = None
            try:
                response = self.client.post(
                    self.url,
                    headers={"X-Run-Id": run_id} if run_id else None,
                    json={
                        "model": self.name,
                        "messages": messages,
                        "temperature": 0,
                        "max_tokens": self.max_tokens,
                        "response_format": {"type": "json_object"},
                    },
                )
                response.raise_for_status()
                body = response.json()
                content = str(body["choices"][0]["message"]["content"])
                usage = body.get("usage") or {}
                start, end = content.find("{"), content.rfind("}")
                candidate = shape.model_validate_json(content[start : end + 1])
                if accept(candidate):
                    answer = candidate
                else:
                    error = "answer rejected"
            # A pydantic ValidationError is a ValueError
            except (httpx2.HTTPError, KeyError, IndexError, TypeError, ValueError) as problem:
                error = type(problem).__name__
            prompt_text = "\n".join(message["content"] for message in messages)
            calls.append(
                Call(
                    agent=agent,
                    kind="llm_call",
                    tool="chat",
                    input=prompt_text,
                    output=content[:2000],
                    # Estimated at four characters per token when the server reports no usage
                    tokens_in=int(usage.get("prompt_tokens", len(prompt_text) // 4)),
                    tokens_out=int(usage.get("completion_tokens", len(content) // 4)),
                    latency_ms=int((time.monotonic() - started) * 1000),
                    retries=attempt,
                    model=self.name,
                    error=error,
                )
            )
            if answer is not None:
                return answer, calls
            self.metrics["invalid_outputs"] += 1
            log.warning("model answer unusable: %s", error)
        self.metrics["fallbacks"] += 1
        calls.append(
            Call(agent=agent, kind="decision", tool="fallback", output="template", model=self.name)
        )
        return None, calls
