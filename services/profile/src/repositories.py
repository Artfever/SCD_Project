"""SQL. Every query that reads or changes a user's data filters by that user."""

from typing import Any

from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from src.database import Connection, Database
from src.errors import NotFoundError
from src.models import Approval, NewTurn, ProfileInput, RunState, VerdictRecord

PROFILE_FIELDS = tuple(ProfileInput.model_fields)

SAVE_PROFILE = """
INSERT INTO profiles (user_id, skills, hours_per_week, weeks_available, team_size, compute, goal,
                      interests, version)
VALUES (%(user_id)s, %(skills)s, %(hours_per_week)s, %(weeks_available)s, %(team_size)s,
        %(compute)s, %(goal)s, %(interests)s, %(version)s)
ON CONFLICT (user_id) DO UPDATE SET
    skills = EXCLUDED.skills, hours_per_week = EXCLUDED.hours_per_week,
    weeks_available = EXCLUDED.weeks_available, team_size = EXCLUDED.team_size,
    compute = EXCLUDED.compute, goal = EXCLUDED.goal, interests = EXCLUDED.interests,
    version = EXCLUDED.version, updated_at = now()
"""

# The newest version of each idea, with its verdict if it has one
LIST_IDEAS = """
SELECT i.id, i.title, i.source, i.created_at, v.version AS latest_version,
       d.verdict, d.stability, d.score, d.confidence
FROM ideas i
JOIN LATERAL (SELECT version FROM idea_versions WHERE idea_id = i.id
              ORDER BY version DESC LIMIT 1) v ON true
LEFT JOIN verdicts d ON d.idea_id = i.id AND d.version = v.version
WHERE i.user_id = %s
ORDER BY i.created_at DESC, i.id
"""

SAVE_RUN = """
INSERT INTO traces_index (run_id, user_id, status, cost_usd, latency_ms, snapshot)
VALUES (%(run_id)s, %(user_id)s, %(status)s, %(cost_usd)s, %(latency_ms)s, %(snapshot)s)
ON CONFLICT (run_id) DO UPDATE SET
    status = EXCLUDED.status, cost_usd = EXCLUDED.cost_usd, latency_ms = EXCLUDED.latency_ms,
    snapshot = EXCLUDED.snapshot, updated_at = now()
-- A run never changes owner
WHERE traces_index.user_id = EXCLUDED.user_id
RETURNING run_id
"""


class Repository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def ping(self) -> None:
        with self.database.connect() as connection:
            connection.execute("SELECT 1")

    # Users

    def add_user(self, user_id: str, email: str, password_hash: str) -> DictRow | None:
        """The new user, or None when the email is taken."""
        with self.database.connect() as connection:
            return connection.execute(
                "INSERT INTO users (id, email, password_hash) VALUES (%s, %s, %s) "
                "ON CONFLICT (email) DO NOTHING RETURNING id, email, created_at",
                (user_id, email, password_hash),
            ).fetchone()

    def find_user(self, email: str) -> DictRow | None:
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT id, email, created_at, password_hash FROM users WHERE email = %s", (email,)
            ).fetchone()

    # Profiles

    def get_profile(self, user_id: str) -> DictRow | None:
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT * FROM profiles WHERE user_id = %s", (user_id,)
            ).fetchone()

    def save_profile(self, user_id: str, profile: ProfileInput) -> int:
        """Store the profile and return its version, raised only when a field changed."""
        values = profile.model_dump()
        with self.database.connect() as connection:
            # Locking the user serialises concurrent saves of the same profile
            user = connection.execute(
                "SELECT id FROM users WHERE id = %s FOR UPDATE", (user_id,)
            ).fetchone()
            if user is None:
                raise NotFoundError("unknown user")
            current = connection.execute(
                "SELECT * FROM profiles WHERE user_id = %s", (user_id,)
            ).fetchone()
            if current is not None and all(current[f] == values[f] for f in PROFILE_FIELDS):
                return int(current["version"])
            version = 1 if current is None else int(current["version"]) + 1
            connection.execute(SAVE_PROFILE, values | {"user_id": user_id, "version": version})
            return version

    # Ideas, versions and verdicts

    def add_idea(
        self, user_id: str, idea_id: str, title: str, source: str, text: str
    ) -> DictRow | None:
        """The new idea with its first version, or None when the user does not exist."""
        with self.database.connect() as connection:
            idea = connection.execute(
                "INSERT INTO ideas (id, user_id, title, source) "
                "SELECT %s, id, %s, %s FROM users WHERE id = %s "
                "RETURNING id, title, source, created_at",
                (idea_id, title, source, user_id),
            ).fetchone()
            if idea is not None:
                connection.execute(
                    "INSERT INTO idea_versions (idea_id, version, text) VALUES (%s, 1, %s)",
                    (idea_id, text),
                )
            return idea

    def list_ideas(self, user_id: str) -> list[DictRow]:
        with self.database.connect() as connection:
            return connection.execute(LIST_IDEAS, (user_id,)).fetchall()

    def get_idea(self, user_id: str, idea_id: str) -> tuple[DictRow, list[DictRow]]:
        with self.database.connect() as connection:
            idea = self._owned_idea(connection, user_id, idea_id)
            versions = connection.execute(
                "SELECT v.version, v.text, v.created_at, d.record AS verdict "
                "FROM idea_versions v "
                "LEFT JOIN verdicts d ON d.idea_id = v.idea_id AND d.version = v.version "
                "WHERE v.idea_id = %s ORDER BY v.version",
                (idea_id,),
            ).fetchall()
        return idea, versions

    def add_version(self, user_id: str, idea_id: str, text: str) -> DictRow:
        with self.database.connect() as connection:
            # The lock stops two requests from taking the same version number
            self._owned_idea(connection, user_id, idea_id, lock=True)
            row = connection.execute(
                "INSERT INTO idea_versions (idea_id, version, text) "
                "SELECT %(idea)s, max(version) + 1, %(text)s FROM idea_versions "
                "WHERE idea_id = %(idea)s RETURNING version, text, created_at",
                {"idea": idea_id, "text": text},
            ).fetchone()
        assert row is not None
        return row

    def save_verdict(
        self, user_id: str, idea_id: str, version: int, verdict: VerdictRecord
    ) -> None:
        with self.database.connect() as connection:
            self._owned_idea(connection, user_id, idea_id, lock=True)
            found = connection.execute(
                "SELECT 1 FROM idea_versions WHERE idea_id = %s AND version = %s",
                (idea_id, version),
            ).fetchone()
            if found is None:
                raise NotFoundError("unknown version")
            # Deleting the old row also removes its dimension scores
            connection.execute(
                "DELETE FROM verdicts WHERE idea_id = %s AND version = %s", (idea_id, version)
            )
            connection.execute(
                "INSERT INTO verdicts "
                "(idea_id, version, verdict, stability, score, confidence, record) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    idea_id,
                    version,
                    verdict.verdict,
                    verdict.stability,
                    verdict.score,
                    verdict.confidence,
                    Jsonb(verdict.model_dump(mode="json")),
                ),
            )
            connection.cursor().executemany(
                "INSERT INTO dimension_scores "
                "(idea_id, version, dimension, score, confidence, evidence_ids) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                [
                    (idea_id, version, s.dimension, s.score, s.confidence, s.evidence_ids)
                    for s in verdict.scores
                ],
            )

    # Conversations

    def add_turn(self, user_id: str, idea_id: str, turn: NewTurn) -> None:
        with self.database.connect() as connection:
            self._owned_idea(connection, user_id, idea_id)
            connection.execute(
                "INSERT INTO conversations (idea_id, role, text) VALUES (%s, %s, %s)",
                (idea_id, turn.role, turn.text),
            )

    def list_turns(self, user_id: str, idea_id: str) -> list[DictRow]:
        with self.database.connect() as connection:
            self._owned_idea(connection, user_id, idea_id)
            return connection.execute(
                "SELECT role, text, created_at FROM conversations WHERE idea_id = %s ORDER BY id",
                (idea_id,),
            ).fetchall()

    # Runs and approvals

    def save_run(self, run_id: str, state: RunState) -> None:
        values: dict[str, Any] = state.model_dump(exclude={"snapshot"})
        values |= {"run_id": run_id, "snapshot": Jsonb(state.snapshot)}
        with self.database.connect() as connection:
            if connection.execute(SAVE_RUN, values).fetchone() is None:
                raise NotFoundError("unknown run")

    def get_run(self, user_id: str, run_id: str) -> DictRow | None:
        with self.database.connect() as connection:
            return connection.execute(
                "SELECT user_id, status, cost_usd, latency_ms, snapshot FROM traces_index "
                "WHERE run_id = %s AND user_id = %s",
                (run_id, user_id),
            ).fetchone()

    def add_approval(self, approval: Approval) -> None:
        with self.database.connect() as connection:
            connection.execute(
                "INSERT INTO approvals (run_id, action, decision) "
                "VALUES (%(run_id)s, %(action)s, %(decision)s)",
                approval.model_dump(),
            )

    @staticmethod
    def _owned_idea(
        connection: Connection, user_id: str, idea_id: str, lock: bool = False
    ) -> DictRow:
        query = "SELECT id, title, source, created_at FROM ideas WHERE id = %s AND user_id = %s"
        if lock:
            query += " FOR UPDATE"
        row = connection.execute(query.encode(), (idea_id, user_id)).fetchone()
        if row is None:
            raise NotFoundError("unknown idea")
        return row
