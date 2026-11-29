import json
from datetime import date

import httpx2

from src.analysis import analyse, choose_k, last_months, monthly_series, relative_slope
from src.cli import main
from src.models import SourceCard

TODAY = date(2026, 11, 28)


def card(
    number: int, topic: str, month: int, source: str = "github", problem: str = ""
) -> SourceCard:
    vector = [1.0, 0.0] if topic == "invoices" else [0.0, 1.0]
    return SourceCard(
        card_id=f"card_{number}",
        name=f"{topic} helper {number}",
        summary=f"Manage {topic} for freelancers" if topic == "invoices" else f"Revise {topic}",
        problem=problem,
        source=source,
        published_at=date(2026, month, 10),
        problem_evidence_id=f"card_{number}#c1",
        embedding=vector,
    )


def corpus() -> list[SourceCard]:
    cards = []
    number = 0
    # Flashcards grow from one to six launches a month, invoices stay at three
    for offset, month in enumerate(range(5, 11)):
        for topic, count in (("flashcards", offset + 1), ("invoices", 3)):
            for index in range(count):
                number += 1
                source = "github" if index % 2 else "devto"
                problem = "I was tired of late invoices." if topic == "invoices" else ""
                cards.append(card(number, topic, month, source, problem))
    return cards


def test_clusters_are_named_and_trends_found() -> None:
    result = analyse(corpus(), TODAY, k=2)
    by_status = {niche.status: niche for niche in result.niches}
    assert "flashcards" in by_status["rising"].name
    assert by_status["rising"].trend_slope > 0
    assert sum(niche.size for niche in result.niches) == len(corpus())
    assert [niche.id for niche in result.niches] == ["niche_01", "niche_02"]


def test_gaps_cite_evidence() -> None:
    (gap,) = analyse(corpus(), TODAY, k=2).gaps
    assert gap.complaints == 18
    assert gap.sources == 2
    assert len(gap.evidence_ids) == 5
    assert all("#c" in evidence for evidence in gap.evidence_ids)


def test_share_is_not_distorted_by_a_heavier_source() -> None:
    cards = [card(1, "invoices", 9, "devto"), card(2, "flashcards", 9, "devto")]
    cards += [card(n, "invoices", 9, "github") for n in range(3, 103)]
    series = monthly_series(cards, [0, 1] + [0] * 100)
    # devto is half invoices, github only invoices
    assert series[0][0].share == 0.75


def test_trend_ignores_the_unfinished_month() -> None:
    assert last_months(TODAY, 2) == [date(2026, 9, 1), date(2026, 10, 1)]
    assert last_months(date(2027, 1, 5), 1) == [date(2026, 12, 1)]
    assert relative_slope([], TODAY) == 0.0


def test_small_inputs() -> None:
    assert analyse([], TODAY).niches == []
    assert choose_k(8) == 2
    assert choose_k(100_000) == 30


def kb(cards: list[SourceCard], stored: list[object]) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.method == "PUT":
            stored.append(json.loads(request.content))
            return httpx2.Response(204)
        return httpx2.Response(200, json=[c.model_dump(mode="json") for c in cards])

    return httpx2.Client(base_url="http://kb", transport=httpx2.MockTransport(handler))


def test_job_stores_the_analysis_and_never_stores_an_empty_one() -> None:
    stored: list[object] = []
    assert main(kb(corpus(), stored)) == 0
    assert len(stored) == 1
    assert main(kb([], stored)) == 1
    assert len(stored) == 1
    down = httpx2.MockTransport(lambda _: httpx2.Response(503))
    assert main(httpx2.Client(base_url="http://kb", transport=down)) == 1
