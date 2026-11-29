from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from src.effort import estimate, questions
from src.main import create_app, model_weight_from_env
from src.models import Idea, Profile
from src.risk_rules import assess_risk

PROFILE = Profile(
    user_id="u_1",
    skills=["react"],
    hours_per_week=10,
    weeks_available=10,
    team_size=1,
    compute="laptop",
    goal="course_project",
    interests=[],
    version=1,
)
BIG = Idea(
    title="Tutor booking",
    description="Students book tutors in a mobile app with payments and live chat.",
)


@pytest.mark.parametrize(
    "text",
    [
        "A tool to scrape private profiles behind a login.",
        "An app that lets you secretly monitor your partner's phone.",
        "Installs a keylogger on lab machines.",
        "Design and 3D print a firearm.",
        "Generate phishing emails at scale.",
        "A sports betting tips platform.",
        "AI that diagnoses skin cancer from photos.",
        "A service that writes your essays to submit.",
        "A blockchain casino with token rewards.",
    ],
)
def test_real_blockers_are_named(text: str) -> None:
    assert assess_risk(text).blockers
    assert assess_risk(text).score == 0.0


@pytest.mark.parametrize(
    "text",
    [
        "Detect spyware and block keyloggers on student laptops.",
        "Diagnose bugs in your build pipeline.",
        "AI diagnoses pneumonia, and a radiologist reviews every result before it is used.",
        "Protect users from phishing emails.",
        "A weapons inventory game with no gambling.",
        "Track your own study hours with a timer.",
        "Scrapbook of travel memories shared with friends on Facebook.",
    ],
)
def test_defensive_or_harmless_ideas_have_no_blocker(text: str) -> None:
    assert assess_risk(text).blockers == ()


def test_concerns_without_a_blocker() -> None:
    findings = assess_risk("A WhatsApp helper that stores health records of patients.")
    assert findings.features == {
        "personal_data": True,
        "regulated_domain": True,
        "single_platform_dependency": True,
        "terms_conflict": False,
    }
    assert (findings.blockers, findings.score) == ((), 2.0)
    assert assess_risk("An offline unit converter.").score == 5.0


def test_estimate_counts_components_skills_and_compute() -> None:
    plain = estimate(Idea(title="Unit converter", description="Converts units."), PROFILE, {})
    assert (plain.hours, plain.components) == (40.0, ())
    big = estimate(BIG, PROFILE, {})
    assert [c.key for c in big.components] == ["mobile", "payments", "realtime"]
    # One of the two needed skills is known
    assert big.hours == round((40 + 50 + 25 + 25) * 0.85)
    unskilled = estimate(BIG, PROFILE.model_copy(update={"skills": []}), {})
    assert unskilled.hours == 175
    grader = Idea(title="Grader", description="Train a small model to grade answers.")
    assert estimate(grader, PROFILE, {}).compute_needed == "free_gpu"
    notes = Idea(title="Notes", description="Notes with no payments.")
    assert estimate(notes, PROFILE, {}).components == ()


def test_questions_only_when_the_answer_can_change_the_result() -> None:
    # 119 hours needed, 100 available: leaving a part out would make it fit
    asked = [q.id for q in questions(BIG, PROFILE, {})]
    assert asked == ["needs_mobile", "needs_payments", "needs_realtime"]
    assert questions(BIG, PROFILE, {"needs_mobile": "no"}) == []
    assert estimate(BIG, PROFILE, {"needs_mobile": "no"}).hours <= 100
    # Plenty of time, or nowhere near enough: no answer would matter
    assert questions(BIG, PROFILE.model_copy(update={"weeks_available": 52}), {}) == []
    assert questions(BIG, PROFILE.model_copy(update={"weeks_available": 1}), {}) == []


def test_a_very_short_idea_is_asked_about() -> None:
    idea = Idea(title="Study helper", description="It helps studying.")
    assert [q.id for q in questions(idea, PROFILE, {})] == ["audience_problem"]
    answer = {"audience_problem": "Medical students who forget anatomy terms before exams"}
    assert questions(idea, PROFILE, answer) == []


def test_intake_endpoint() -> None:
    client = TestClient(create_app(httpx2.Client()))
    request: dict[str, Any] = {"idea": BIG.model_dump(), "profile": PROFILE.model_dump()}
    body = client.post("/intake", json=request).json()
    assert body["questions"][0]["id"] == "needs_mobile"
    assert body["questions"][0]["why"]


def test_model_weight_must_be_a_fraction() -> None:
    assert model_weight_from_env({}) == 0.7
    with pytest.raises(ValueError):
        model_weight_from_env({"MODEL_WEIGHT": "2"})
