"""Optional model judge. It can only withdraw support, never grant it."""

import logging

import httpx2
from pydantic import BaseModel

from src.prompts import Prompt

log = logging.getLogger("critic")
ATTEMPTS = 2


class Opinion(BaseModel):
    supported: bool
    reason: str = ""


class Judge:
    def __init__(self, url: str, model: str, prompt: Prompt, client: httpx2.Client) -> None:
        self.url = f"{url.rstrip('/')}/v1/chat/completions"
        self.model = model
        self.prompt = prompt
        self.client = client

    def opinion(self, claim: str, quotes: list[str]) -> Opinion | None:
        """None when the model gives no usable answer."""
        body = {
            "model": self.model,
            "messages": self.prompt.messages(
                claim=claim, evidence="\n".join(f"- {quote}" for quote in quotes)
            ),
            "temperature": 0,
            "max_tokens": 200,
            "response_format": {"type": "json_object"},
        }
        for _ in range(ATTEMPTS):
            try:
                response = self.client.post(self.url, json=body)
                response.raise_for_status()
                content = str(response.json()["choices"][0]["message"]["content"])
                start, end = content.find("{"), content.rfind("}")
                return Opinion.model_validate_json(content[start : end + 1])
            # A pydantic ValidationError is a ValueError
            except (httpx2.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
                log.warning("judge failed: %s", type(error).__name__)
        return None
