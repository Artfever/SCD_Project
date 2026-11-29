"""The smallest state machine that is still explicit: one handler per state, checked moves."""

from collections.abc import Awaitable, Callable, Mapping
from enum import StrEnum


class TransitionError(Exception):
    """A handler asked for a move the table does not allow."""


async def drive[State: StrEnum](
    start: State,
    done: State,
    handlers: Mapping[State, Callable[[], Awaitable[State]]],
    transitions: Mapping[State, frozenset[State]],
    on_enter: Callable[[State], None],
) -> list[State]:
    """Run handlers until `done` and return the states visited."""
    state = start
    visited = [state]
    while state != done:
        on_enter(state)
        following = await handlers[state]()
        if following not in transitions[state]:
            raise TransitionError(f"{state} may not move to {following}")
        state = following
        visited.append(state)
    return visited
