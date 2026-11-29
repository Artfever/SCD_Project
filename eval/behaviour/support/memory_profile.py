"""Run the real profile service with an in-memory repository, for machines without Postgres.

Started from services/profile, so `src` is the profile service. Only the SQL layer is replaced:
routes, services, validation, password hashing and cache keys are the real ones.
Usage: python memory_profile.py <port>
"""

import sys
from datetime import UTC, datetime
from typing import Any

import uvicorn

from src.database import Database
from src.errors import NotFoundError
from src.main import create_app
from src.models import Approval, NewTurn, ProfileInput, RunState, VerdictRecord
from src.repositories import Repository

Row = dict[str, Any]


class MemoryRepository(Repository):
    def __init__(self) -> None:
        super().__init__(Database(""))
        self.users: dict[str, Row] = {}
        self.profiles: dict[str, Row] = {}
        self.ideas: dict[str, Row] = {}
        self.runs: dict[str, Row] = {}
        self.turns: dict[str, list[Row]] = {}
        self.approvals: list[Approval] = []

    def ping(self) -> None:
        return None

    def add_user(self, user_id: str, email: str, password_hash: str) -> Row | None:
        if self.find_user(email):
            return None
        row = {"id": user_id, "email": email, "password_hash": password_hash}
        self.users[user_id] = row | {"created_at": datetime.now(UTC)}
        return self.users[user_id]

    def find_user(self, email: str) -> Row | None:
        return next((u for u in self.users.values() if u["email"] == email), None)

    def get_profile(self, user_id: str) -> Row | None:
        return self.profiles.get(user_id)

    def save_profile(self, user_id: str, profile: ProfileInput) -> int:
        if user_id not in self.users:
            raise NotFoundError("unknown user")
        values = profile.model_dump()
        current = self.profiles.get(user_id)
        if current and all(current[name] == values[name] for name in values):
            return int(current["version"])
        version = current["version"] + 1 if current else 1
        self.profiles[user_id] = values | {"user_id": user_id, "version": version}
        return int(version)

    def add_idea(
        self, user_id: str, idea_id: str, title: str, source: str, text: str
    ) -> Row | None:
        if user_id not in self.users:
            return None
        now = datetime.now(UTC)
        self.ideas[idea_id] = {
            "id": idea_id,
            "user_id": user_id,
            "title": title,
            "source": source,
            "created_at": now,
            "versions": [{"version": 1, "text": text, "created_at": now, "verdict": None}],
        }
        return self.ideas[idea_id]

    def list_ideas(self, user_id: str) -> list[Row]:
        rows = []
        for idea in self.ideas.values():
            if idea["user_id"] != user_id:
                continue
            latest = idea["versions"][-1]
            verdict = latest["verdict"] or {}
            rows.append(
                idea
                | {"latest_version": latest["version"]}
                | {k: verdict.get(k) for k in ("verdict", "stability", "score", "confidence")}
            )
        return rows

    def get_idea(self, user_id: str, idea_id: str) -> tuple[Row, list[Row]]:
        idea = self._owned(user_id, idea_id)
        return idea, idea["versions"]

    def add_version(self, user_id: str, idea_id: str, text: str) -> Row:
        versions = self._owned(user_id, idea_id)["versions"]
        row = {
            "version": len(versions) + 1,
            "text": text,
            "created_at": datetime.now(UTC),
            "verdict": None,
        }
        versions.append(row)
        return row

    def save_verdict(
        self, user_id: str, idea_id: str, version: int, verdict: VerdictRecord
    ) -> None:
        versions = self._owned(user_id, idea_id)["versions"]
        if not 1 <= version <= len(versions):
            raise NotFoundError("unknown version")
        versions[version - 1]["verdict"] = verdict.model_dump(mode="json")

    def add_turn(self, user_id: str, idea_id: str, turn: NewTurn) -> None:
        self._owned(user_id, idea_id)
        row = turn.model_dump() | {"created_at": datetime.now(UTC)}
        self.turns.setdefault(idea_id, []).append(row)

    def list_turns(self, user_id: str, idea_id: str) -> list[Row]:
        self._owned(user_id, idea_id)
        return self.turns.get(idea_id, [])

    def save_run(self, run_id: str, state: RunState) -> None:
        current = self.runs.get(run_id)
        if current and current["user_id"] != state.user_id:
            raise NotFoundError("unknown run")
        self.runs[run_id] = state.model_dump()

    def get_run(self, user_id: str, run_id: str) -> Row | None:
        row = self.runs.get(run_id)
        return row if row and row["user_id"] == user_id else None

    def add_approval(self, approval: Approval) -> None:
        self.approvals.append(approval)

    def _owned(self, user_id: str, idea_id: str) -> Row:
        idea = self.ideas.get(idea_id)
        if idea is None or idea["user_id"] != user_id:
            raise NotFoundError("unknown idea")
        return idea


if __name__ == "__main__":
    uvicorn.run(create_app(MemoryRepository()), port=int(sys.argv[1]), log_level="warning")
