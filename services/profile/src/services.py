"""The rules of M2: accounts, what a user owns, and the one place where cache keys are built."""

import hashlib
import json
import uuid
from collections import Counter
from urllib.parse import quote

from src import passwords
from src.cache import Cache
from src.errors import BadCredentialsError, ConflictError, InvalidError, NotFoundError
from src.models import (
    Approval,
    CacheEntry,
    CacheKey,
    CacheLookup,
    CreatedIdea,
    Credentials,
    IdeaDetail,
    IdeaSummary,
    LatestVerdict,
    NewIdea,
    NewTurn,
    Profile,
    ProfileInput,
    RunState,
    Turn,
    User,
    VerdictRecord,
    Version,
    VersionDetail,
)
from src.repositories import Repository


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


class Accounts:
    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def register(self, credentials: Credentials) -> User:
        row = self.repository.add_user(
            _new_id("u"), credentials.email, passwords.hash_password(credentials.password)
        )
        if row is None:
            raise ConflictError("this email is already registered")
        return User.model_validate(row)

    def verify(self, credentials: Credentials) -> User:
        row = self.repository.find_user(credentials.email)
        stored = row["password_hash"] if row else passwords.UNKNOWN_USER_HASH
        if not passwords.verify_password(credentials.password, stored) or row is None:
            raise BadCredentialsError("invalid email or password")
        return User.model_validate(row)


class Library:
    """Profiles, ideas, verdicts, runs and conversations, always within one user."""

    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def profile(self, user_id: str) -> Profile:
        row = self.repository.get_profile(user_id)
        if row is None:
            raise NotFoundError("no profile saved")
        return Profile.model_validate({name: row[name] for name in Profile.model_fields})

    def save_profile(self, user_id: str, profile: ProfileInput) -> Profile:
        version = self.repository.save_profile(user_id, profile)
        return Profile(user_id=user_id, version=version, **profile.model_dump())

    def create_idea(self, user_id: str, idea: NewIdea) -> CreatedIdea:
        row = self.repository.add_idea(user_id, _new_id("idea"), idea.title, idea.source, idea.text)
        if row is None:
            raise NotFoundError("unknown user")
        return CreatedIdea.model_validate(row | {"version": 1})

    def ideas(self, user_id: str) -> list[IdeaSummary]:
        return [
            IdeaSummary.model_validate(
                row | {"latest": LatestVerdict.model_validate(row) if row["verdict"] else None}
            )
            for row in self.repository.list_ideas(user_id)
        ]

    def idea(self, user_id: str, idea_id: str) -> IdeaDetail:
        idea, versions = self.repository.get_idea(user_id, idea_id)
        return IdeaDetail.model_validate(
            idea | {"versions": [VersionDetail.model_validate(row) for row in versions]}
        )

    def add_version(self, user_id: str, idea_id: str, text: str) -> Version:
        return Version.model_validate(self.repository.add_version(user_id, idea_id, text))

    def save_verdict(
        self, user_id: str, idea_id: str, version: int, verdict: VerdictRecord
    ) -> None:
        if (verdict.idea_id, verdict.version) != (idea_id, version):
            raise InvalidError("the verdict belongs to another idea or version")
        self.repository.save_verdict(user_id, idea_id, version, verdict)

    def add_turn(self, user_id: str, idea_id: str, turn: NewTurn) -> None:
        self.repository.add_turn(user_id, idea_id, turn)

    def turns(self, user_id: str, idea_id: str) -> list[Turn]:
        return [Turn.model_validate(row) for row in self.repository.list_turns(user_id, idea_id)]

    def save_run(self, run_id: str, state: RunState) -> None:
        self.repository.save_run(run_id, state)

    def run(self, user_id: str, run_id: str) -> RunState:
        row = self.repository.get_run(user_id, run_id)
        if row is None:
            raise NotFoundError("unknown run")
        return RunState.model_validate(row)

    def add_approval(self, approval: Approval) -> None:
        self.repository.add_approval(approval)


class ResultCache:
    """Cached verdicts and retrieval. A new profile or rule gives a new key, never an old answer."""

    def __init__(self, cache: Cache, default_ttl: int = 3600) -> None:
        self.cache = cache
        self.default_ttl = default_ttl
        self.metrics: Counter[str] = Counter()

    @staticmethod
    def key(parts: CacheKey) -> str:
        def escape(value: str) -> str:
            # Escapes ':' so that no field can pretend to be two
            return quote(value, safe="@,._-")

        subject = hashlib.sha256(parts.subject.encode()).hexdigest()
        return (
            f"{parts.kind}:v1:{escape(parts.user_id)}:p{parts.profile_version}"
            f":r{escape(parts.rubric_version)}:w{escape(parts.weights_version)}:{subject}"
        )

    def lookup(self, parts: CacheKey) -> CacheLookup:
        key = self.key(parts)
        stored = self.cache.get(key)
        self.metrics["hits" if stored is not None else "misses"] += 1
        if stored is None:
            return CacheLookup(hit=False, key=key)
        return CacheLookup(hit=True, key=key, value=json.loads(stored))

    def store(self, entry: CacheEntry) -> str:
        key = self.key(entry)
        self.cache.set(key, json.dumps(entry.value), entry.ttl_seconds or self.default_ttl)
        return key
