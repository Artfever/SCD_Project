"""Read every card from M6, analyse, and store the result there."""

import os
from datetime import UTC, date, datetime

import httpx2

from src.analysis import analyse
from src.models import SourceCard, Summary

PAGE = 500


def knowledge_base() -> httpx2.Client:
    return httpx2.Client(base_url=os.environ.get("KB_URL", "http://kb:8000"), timeout=300)


def read_cards(client: httpx2.Client) -> list[SourceCard]:
    cards: list[SourceCard] = []
    after = ""
    while True:
        response = client.get("/export", params={"after": after, "limit": PAGE})
        response.raise_for_status()
        page = [SourceCard.model_validate(item) for item in response.json()]
        cards += page
        if len(page) < PAGE:
            return cards
        after = page[-1].card_id


def run(client: httpx2.Client, today: date | None = None) -> Summary:
    cards = read_cards(client)
    result = analyse(cards, today or datetime.now(UTC).date())
    if result.niches:
        # An empty analysis never replaces a stored one
        client.put("/niches", json=result.model_dump(mode="json")).raise_for_status()
    return Summary(
        cards=len(cards),
        niches=len(result.niches),
        gaps=len(result.gaps),
        rising=sum(n.status == "rising" for n in result.niches),
        saturated=sum(n.status == "saturated" for n in result.niches),
    )
