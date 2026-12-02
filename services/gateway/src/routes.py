"""The public API (contracts/API.md, M1). Ownership always comes from the token."""

import asyncio
import re
from typing import Annotated, Any

import httpx2
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import Response, StreamingResponse

from src.models import (
    ID_PATTERN,
    AnswerRequest,
    ApproveRequest,
    ChallengeRequest,
    Credentials,
    DiscoverRequest,
    ProfileInput,
    Session,
    User,
    ValidateRequest,
    WhatIfRequest,
)
from src.security import Security
from src.tokens import Identity
from src.upstream import Upstream, relay

# Ids go into upstream URLs, so characters such as ? or # must never get through
PathId = Annotated[str, Path(pattern=ID_PATTERN)]


def auth_routes(security: Security, upstream: Upstream) -> APIRouter:
    router = APIRouter(dependencies=[Depends(security.anonymous)])

    def session(response: httpx2.Response) -> Session:
        user = User.model_validate(response.json())
        token = security.issue(Identity(user_id=user.id, email=user.email))
        return Session(token=token, user=user)

    @router.post("/auth/register")
    async def register(body: Credentials) -> Session:
        return session(await upstream.call("profile", "POST", "/users", json=body.model_dump()))

    @router.post("/auth/login")
    async def login(body: Credentials) -> Session:
        try:
            response = await upstream.call(
                "profile",
                "POST",
                "/users/verify",
                json=body.model_dump(),
                also_pass=frozenset({401}),
            )
        except HTTPException as error:
            if error.status_code == 401:
                security.metrics.events["auth_failures"] += 1
            raise
        return session(response)

    return router


def api_routes(security: Security, upstream: Upstream, long_timeout: float) -> APIRouter:
    router = APIRouter()
    Caller = Annotated[Identity, Depends(security.user)]

    async def worker(identity: Caller) -> Identity:
        await security.starting_work(identity)
        return identity

    Worker = Annotated[Identity, Depends(worker)]

    def owner(identity: Identity) -> str:
        return f"/users/{identity.user_id}"

    # Profile

    @router.get("/profile")
    async def profile(caller: Caller) -> Response:
        return relay(await upstream.call("profile", "GET", f"{owner(caller)}/profile"))

    @router.put("/profile")
    async def save_profile(body: ProfileInput, caller: Caller) -> Response:
        return relay(
            await upstream.call(
                "profile", "PUT", f"{owner(caller)}/profile", json=body.model_dump()
            )
        )

    # Runs

    async def start(run: dict[str, Any], caller: Identity) -> Response:
        body = {key: value for key, value in run.items() if value is not None}
        return relay(
            await upstream.call(
                "orchestrator", "POST", "/runs", json=body | {"user_id": caller.user_id}
            )
        )

    @router.post("/validate", status_code=202)
    async def validate(body: ValidateRequest, caller: Worker) -> Response:
        text = await upstream.screen(body.text)
        title = await upstream.screen(body.title, short=True) if body.title else None
        return await start(
            {"kind": "validate", "text": text, "title": title, "idea_id": body.idea_id}, caller
        )

    @router.post("/discover", status_code=202)
    async def discover(body: DiscoverRequest, caller: Worker) -> Response:
        niche = await upstream.screen(body.niche, short=True) if body.niche else None
        return await start({"kind": "discover", "niche": niche, "count": body.count}, caller)

    async def view(run_id: str, caller: Identity) -> httpx2.Response:
        """The run, only if it belongs to the caller (404 otherwise)."""
        return await upstream.call(
            "orchestrator", "GET", f"/runs/{run_id}", params={"user_id": caller.user_id}
        )

    @router.get("/runs/{run_id}")
    async def run(run_id: PathId, caller: Caller) -> Response:
        return relay(await view(run_id, caller))

    @router.get("/runs/{run_id}/events")
    async def events(
        run_id: PathId, caller: Caller, after: Annotated[int, Query(ge=0)] = 0
    ) -> StreamingResponse:
        return await upstream.events(
            "orchestrator", f"/runs/{run_id}/events", {"user_id": caller.user_id, "after": after}
        )

    @router.get("/runs/{run_id}/trace")
    async def trace(run_id: PathId, caller: Caller) -> Response:
        # M13 does not know owners, so ownership is checked first
        await view(run_id, caller)
        return relay(await upstream.call("agentops", "GET", f"/runs/{run_id}/trace"))

    @router.post("/runs/{run_id}/answer")
    async def answer(run_id: PathId, body: AnswerRequest, caller: Caller) -> Response:
        cleaned = await asyncio.gather(
            *(upstream.screen(text, short=True) for text in body.answers.values())
        )
        payload = {
            "user_id": caller.user_id,
            "answers": dict(zip(body.answers, cleaned, strict=True)),
        }
        return relay(
            await upstream.call("orchestrator", "POST", f"/runs/{run_id}/answer", json=payload)
        )

    @router.post("/runs/{run_id}/approve")
    async def approve(run_id: PathId, body: ApproveRequest, caller: Caller) -> Response:
        payload = {"user_id": caller.user_id, "approved": body.approved}
        return relay(
            await upstream.call("orchestrator", "POST", f"/runs/{run_id}/approve", json=payload)
        )

    # Ideas

    @router.post("/ideas/{idea_id}/challenge")
    async def challenge(idea_id: PathId, body: ChallengeRequest, caller: Worker) -> Response:
        payload = body.model_dump(exclude_none=True) | {"user_id": caller.user_id}
        return relay(
            await upstream.call(
                "orchestrator",
                "POST",
                f"/ideas/{idea_id}/challenge",
                json=payload,
                timeout=long_timeout,
            )
        )

    @router.post("/ideas/{idea_id}/whatif")
    async def whatif(idea_id: PathId, body: WhatIfRequest, caller: Worker) -> Response:
        payload = body.model_dump(exclude_none=True) | {"user_id": caller.user_id}
        if body.text:
            payload["text"] = await upstream.screen(body.text)
        return relay(
            await upstream.call(
                "orchestrator",
                "POST",
                f"/ideas/{idea_id}/whatif",
                json=payload,
                timeout=long_timeout,
            )
        )

    @router.get("/ideas")
    async def ideas(caller: Caller) -> Response:
        return relay(await upstream.call("profile", "GET", f"{owner(caller)}/ideas"))

    @router.get("/ideas/{idea_id}/versions")
    async def versions(idea_id: PathId, caller: Caller) -> Response:
        return relay(await upstream.call("profile", "GET", f"{owner(caller)}/ideas/{idea_id}"))

    @router.get("/compare")
    async def compare(ids: str, caller: Caller) -> list[dict[str, Any]]:
        wanted = list(dict.fromkeys(part.strip() for part in ids.split(",") if part.strip()))
        if not 2 <= len(wanted) <= 4 or not all(re.fullmatch(ID_PATTERN, i) for i in wanted):
            raise HTTPException(422, "ids needs 2 to 4 different idea ids")
        answers = await asyncio.gather(
            *(upstream.call("profile", "GET", f"{owner(caller)}/ideas/{i}") for i in wanted)
        )
        return [_latest(answer.json()) for answer in answers]

    # Knowledge and operations

    @router.get("/niches")
    async def niches(caller: Caller) -> Response:
        return relay(await upstream.call("analyst", "GET", "/niches"))

    @router.get("/dashboard")
    async def dashboard(caller: Caller) -> Response:
        return relay(await upstream.call("agentops", "GET", "/dashboard"))

    @router.get("/drift")
    async def drift(caller: Caller) -> Response:
        return relay(await upstream.call("agentops", "GET", "/drift"))

    @router.post("/drift")
    async def new_drift(caller: Worker) -> Response:
        return relay(await upstream.call("agentops", "POST", "/drift", timeout=long_timeout))

    return router


def _latest(idea: dict[str, Any]) -> dict[str, Any]:
    """The newest version that has a verdict, or the newest version without one."""
    versions = idea["versions"]
    chosen = next((v for v in reversed(versions) if v["verdict"]), versions[-1])
    return {
        "id": idea["id"],
        "title": idea["title"],
        "version": chosen["version"],
        "verdict": chosen["verdict"],
    }
