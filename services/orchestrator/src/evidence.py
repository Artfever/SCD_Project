"""Pure rules about evidence ids: what a score may cite and which claims the critic backed."""

from collections.abc import Iterable, Mapping

from src.records import CheckResponse, CheckResult, Claim, DimensionScore, EvidenceItem, EvidenceRef


def cited_ids(scores: Iterable[DimensionScore]) -> list[str]:
    """Ids cited by scores that were given, in order, without repeats."""
    return list(dict.fromkeys(i for s in scores if not s.abstained for i in s.evidence_ids))


def restrict(score: DimensionScore, allowed: set[str]) -> DimensionScore:
    """Drop citations that are unknown or blocked. A score without evidence is no score."""
    if score.abstained:
        return score
    kept = [i for i in score.evidence_ids if i in allowed]
    if not kept:
        return score.abstain("None of the cited evidence could be used.")
    return score if kept == score.evidence_ids else score.model_copy(update={"evidence_ids": kept})


def consistent(score: DimensionScore) -> DimensionScore:
    """Make an answer obey the score contract: either scored and cited, or abstained."""
    if score.abstained:
        return score.abstain(score.reason)
    if score.score is None or not score.evidence_ids:
        return score.abstain("The score cited no evidence.")
    return score


def refs(ids: Iterable[str], evidence: Mapping[str, EvidenceItem]) -> list[EvidenceRef]:
    return [
        EvidenceRef(
            evidence_id=i,
            card_id=evidence[i].card_id,
            source=evidence[i].source,
            url=evidence[i].url,
        )
        for i in ids
        if i in evidence
    ]


def platforms_and_sources(ids: Iterable[str], evidence: Mapping[str, EvidenceItem]) -> list[int]:
    items = [evidence[i] for i in ids if i in evidence]
    return [len({item.card_id for item in items}), len({item.source for item in items})]


def result_for(claim: Claim, response: CheckResponse | None) -> CheckResult | None:
    if response is None:
        return None
    return next(
        (
            r
            for r in response.results
            if r.claim == claim.claim and r.dimension in (None, claim.dimension)
        ),
        None,
    )


def supported(claim: Claim, response: CheckResponse | None) -> bool:
    """Backed by the critic and by at least one cited item that was not blocked."""
    result = result_for(claim, response)
    if result is None or not result.supported or response is None:
        return False
    return bool(set(claim.evidence_ids) - set(response.blocked_evidence))


# Blended in from the model, so they are not facts computed in code
MODEL_VALUES = frozenset({"model_score", "feature_score"})


def computed_values(claim: Claim, scores: Iterable[DimensionScore]) -> dict[str, object]:
    """The scalar features behind a scorer's own claim, which the critic may rely on."""
    features = next((s.features for s in scores if s.dimension == claim.dimension), {})
    return {
        name: value
        for name, value in features.items()
        if name not in MODEL_VALUES and isinstance(value, int | float | str | bool)
    }
