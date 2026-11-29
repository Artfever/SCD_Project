"""HTTP routes. Internal only: the caller has authenticated the user and passes `user_id`."""

from fastapi import APIRouter

from src.models import (
    Approval,
    CacheEntry,
    CacheKey,
    CacheLookup,
    CacheStored,
    CreatedIdea,
    Credentials,
    IdeaDetail,
    IdeaSummary,
    NewIdea,
    NewTurn,
    NewVersion,
    Profile,
    ProfileInput,
    RunState,
    Turn,
    User,
    VerdictRecord,
    Version,
)
from src.services import Accounts, Library, ResultCache

USER = "/users/{user_id}"
IDEA = "/users/{user_id}/ideas/{idea_id}"


def account_routes(accounts: Accounts) -> APIRouter:
    router = APIRouter()

    @router.post("/users", status_code=201)
    def register(body: Credentials) -> User:
        return accounts.register(body)

    @router.post("/users/verify")
    def verify(body: Credentials) -> User:
        return accounts.verify(body)

    return router


def library_routes(library: Library) -> APIRouter:
    router = APIRouter()

    @router.get(f"{USER}/profile")
    def profile(user_id: str) -> Profile:
        return library.profile(user_id)

    @router.put(f"{USER}/profile")
    def save_profile(user_id: str, body: ProfileInput) -> Profile:
        return library.save_profile(user_id, body)

    @router.post(f"{USER}/ideas", status_code=201)
    def create_idea(user_id: str, body: NewIdea) -> CreatedIdea:
        return library.create_idea(user_id, body)

    @router.get(f"{USER}/ideas")
    def ideas(user_id: str) -> list[IdeaSummary]:
        return library.ideas(user_id)

    @router.get(IDEA)
    def idea(user_id: str, idea_id: str) -> IdeaDetail:
        return library.idea(user_id, idea_id)

    @router.post(f"{IDEA}/versions", status_code=201)
    def add_version(user_id: str, idea_id: str, body: NewVersion) -> Version:
        return library.add_version(user_id, idea_id, body.text)

    @router.put(IDEA + "/versions/{version}/verdict", status_code=204)
    def save_verdict(user_id: str, idea_id: str, version: int, body: VerdictRecord) -> None:
        library.save_verdict(user_id, idea_id, version, body)

    @router.post(f"{IDEA}/turns", status_code=204)
    def add_turn(user_id: str, idea_id: str, body: NewTurn) -> None:
        library.add_turn(user_id, idea_id, body)

    @router.get(f"{IDEA}/turns")
    def turns(user_id: str, idea_id: str) -> list[Turn]:
        return library.turns(user_id, idea_id)

    @router.put("/runs/{run_id}", status_code=204)
    def save_run(run_id: str, body: RunState) -> None:
        library.save_run(run_id, body)

    @router.get("/runs/{run_id}")
    def run(run_id: str, user_id: str) -> RunState:
        return library.run(user_id, run_id)

    @router.post("/approvals", status_code=204)
    def approval(body: Approval) -> None:
        library.add_approval(body)

    return router


def cache_routes(results: ResultCache) -> APIRouter:
    router = APIRouter()

    @router.post("/cache/lookup")
    def lookup(body: CacheKey) -> CacheLookup:
        return results.lookup(body)

    @router.post("/cache/store")
    def store(body: CacheEntry) -> CacheStored:
        return CacheStored(key=results.store(body))

    return router
