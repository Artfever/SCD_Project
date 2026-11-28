"""Cluster cards into niches, follow them month by month and list gaps. No language model."""

import math
from collections import Counter
from datetime import date

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer

from src.models import Analysis, Gap, MonthStat, Niche, NicheStatus, SourceCard

TREND_MONTHS = 6
# Relative change of share per month beyond which a niche counts as moving
TREND_THRESHOLD = 0.05
MIN_COMPLAINTS = 3
EVIDENCE_PER_GAP = 5
# Words that appear in nearly every launch post and say nothing about the niche
FILLER = frozenset(
    "app apps tool tools built build using use uses used new open source free like just make made "
    "show hn project projects simple easy fast based platform https http com www github dev "
    "ai agent agents code data web way work lets help helps don doesn time need want "
    "really thing things people years ago day started building created make makes".split()
)


def choose_k(n_cards: int) -> int:
    return max(2, min(30, round(math.sqrt(n_cards / 6))))


def cluster(embeddings: list[list[float]], k: int, seed: int = 0) -> list[int]:
    vectors = np.asarray(embeddings, dtype=np.float32)
    model = KMeans(n_clusters=min(k, len(vectors)), n_init=10, random_state=seed)
    return [int(label) for label in model.fit_predict(vectors)]


def top_terms(texts: list[str], labels: list[int], count: int = 4) -> dict[int, list[str]]:
    """Words used by many cards of a cluster and clearly more often there than elsewhere.

    Each word counts once per card. The weight is the share of the cluster using it times the log of
    how much higher that share is than overall, so a word from a handful of cards cannot name it.
    """
    vectoriser = CountVectorizer(
        binary=True,
        stop_words=sorted(ENGLISH_STOP_WORDS | FILLER),
        token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z+#-]{2,}\b",
        min_df=3 if len(texts) >= 100 else 1,
    )
    try:
        matrix = vectoriser.fit_transform(texts)
    except ValueError:  # nothing but stop words
        return {label: [] for label in set(labels)}
    words = vectoriser.get_feature_names_out()
    overall = np.asarray(matrix.mean(axis=0)).ravel()
    terms = {}
    for label in sorted(set(labels)):
        rows = [index for index, other in enumerate(labels) if other == label]
        inside = np.asarray(matrix[rows].mean(axis=0)).ravel()
        weights = inside * np.log(np.maximum(inside, 1e-12) / overall)
        best = np.argsort(-weights, kind="stable")[:count]
        terms[label] = [str(words[i]) for i in best if weights[i] > 0]
    return terms


def month_of(day: date) -> date:
    return day.replace(day=1)


def last_months(today: date, count: int) -> list[date]:
    """The last `count` complete months, oldest first. The current month is not complete."""
    months = []
    current = month_of(today)
    for _ in range(count):
        current = month_of(date.fromordinal(current.toordinal() - 1))
        months.append(current)
    return months[::-1]


def monthly_series(cards: list[SourceCard], labels: list[int]) -> dict[int, list[MonthStat]]:
    """Launches and share per niche and month.

    The share is averaged over sources, so a source sampled more heavily than another, or capped
    per month, does not look like a trend.
    """
    totals: Counter[tuple[date, str]] = Counter()
    counts: Counter[tuple[int, date, str]] = Counter()
    for card, label in zip(cards, labels, strict=True):
        if card.published_at:
            month = month_of(card.published_at)
            totals[(month, card.source)] += 1
            counts[(label, month, card.source)] += 1
    months = sorted({month for month, _ in totals})
    series: dict[int, list[MonthStat]] = {}
    for label in sorted(set(labels)):
        points = []
        for month in months:
            sources = [source for m, source in totals if m == month]
            shares = [counts[(label, month, s)] / totals[(month, s)] for s in sources]
            points.append(
                MonthStat(
                    month=month,
                    launches=sum(counts[(label, month, s)] for s in sources),
                    share=sum(shares) / len(shares),
                )
            )
        series[label] = points
    return series


def relative_slope(series: list[MonthStat], today: date) -> float:
    """Least squares slope of the share over recent complete months, divided by its mean."""
    wanted = last_months(today, TREND_MONTHS)
    shares = {point.month: point.share for point in series}
    present = [(index, shares[month]) for index, month in enumerate(wanted) if month in shares]
    if len(present) < 3:
        return 0.0
    x = np.array([p[0] for p in present], dtype=float)
    y = np.array([p[1] for p in present], dtype=float)
    if y.mean() == 0:
        return 0.0
    return float(np.polyfit(x, y, 1)[0] / y.mean())


def status_of(slope: float, size: int, large: float) -> NicheStatus:
    if slope > TREND_THRESHOLD:
        return "rising"
    if size >= large:
        return "saturated"
    if slope < -TREND_THRESHOLD:
        return "declining"
    return "flat"


def find_gaps(niche: Niche, members: list[SourceCard], largest: int) -> Gap | None:
    """A niche where people complain, scored higher when it is less crowded."""
    complaints = [card for card in members if card.problem]
    if len(complaints) < MIN_COMPLAINTS:
        return None
    complaints.sort(key=lambda card: (-card.points, card.card_id))
    sources = len({card.source for card in complaints})
    ratio = len(complaints) / len(members)
    crowding = len(members) / largest
    return Gap(
        id=f"gap_{niche.id}",
        niche_id=niche.id,
        description=complaints[0].problem,
        evidence_ids=[card.problem_evidence_id for card in complaints[:EVIDENCE_PER_GAP]],
        complaints=len(complaints),
        sources=sources,
        score=round(ratio * (1 - crowding / 2) * min(sources, 3) / 3, 4),
    )


def analyse(cards: list[SourceCard], today: date, k: int | None = None) -> Analysis:
    if len(cards) < 2:
        return Analysis(niches=[], gaps=[])
    labels = cluster([card.embedding for card in cards], k or choose_k(len(cards)))
    terms = top_terms([f"{c.name} {c.summary} {' '.join(c.niche_tags)}" for c in cards], labels)
    series = monthly_series(cards, labels)
    sizes = Counter(labels)
    large = float(np.percentile(list(sizes.values()), 75))
    niches, gaps = [], []
    # Numbered by size so that ids do not depend on the cluster algorithm's internal order
    ordered = sorted(sizes, key=lambda label: (-sizes[label], terms[label]))
    for number, label in enumerate(ordered, start=1):
        members = [card for card, other in zip(cards, labels, strict=True) if other == label]
        slope = relative_slope(series[label], today)
        niche = Niche(
            id=f"niche_{number:02d}",
            name=" / ".join(terms[label][:3]) or f"niche {number}",
            terms=terms[label],
            size=sizes[label],
            trend_slope=round(slope, 4),
            status=status_of(slope, sizes[label], large),
            card_ids=[card.card_id for card in members],
            months=series[label],
        )
        niches.append(niche)
        gap = find_gaps(niche, members, max(sizes.values()))
        if gap:
            gaps.append(gap)
    return Analysis(niches=niches, gaps=sorted(gaps, key=lambda g: (-g.score, g.id)))
