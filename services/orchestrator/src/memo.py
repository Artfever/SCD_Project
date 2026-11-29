"""Remember agent answers so a re-run only repeats what changed.

The key holds exactly the inputs an agent depends on. Only the feasibility agent reads the
profile, so a change of hours reruns it and nothing else.
"""

import hashlib
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

from src.records import AssessResponse, Profile
from src.services import encode

MAX_ENTRIES = 500


def assess_key(agent: str, payload: dict[str, Any], profile: Profile, rubrics: str) -> str:
    inputs: dict[str, Any] = {
        "agent": agent,
        "user": profile.user_id,
        "idea": payload["idea"],
        "answers": payload["answers"],
        "niche": payload.get("niche"),
        "rubrics": rubrics,
    }
    if agent == "feasibility":
        inputs["profile"] = profile.model_dump(exclude={"user_id", "version"})
    return hashlib.sha256(encode(inputs).encode()).hexdigest()


class Memo:
    def __init__(self, ttl: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl = ttl
        self.clock = clock
        self._entries: OrderedDict[str, tuple[float, AssessResponse]] = OrderedDict()

    def get(self, key: str) -> AssessResponse | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if self.clock() > entry[0]:
            del self._entries[key]
            return None
        self._entries.move_to_end(key)
        return entry[1].model_copy(deep=True)

    def put(self, key: str, value: AssessResponse) -> None:
        self._entries[key] = (self.clock() + self.ttl, value.model_copy(deep=True))
        self._entries.move_to_end(key)
        while len(self._entries) > MAX_ENTRIES:
            self._entries.popitem(last=False)
