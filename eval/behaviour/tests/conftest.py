from collections.abc import Iterator

import pytest
from stack import Stack, running_stack, throwaway_database
from world import World


@pytest.fixture(scope="session")
def world() -> Iterator[World]:
    outside = World()
    try:
        yield outside
    finally:
        outside.close()


@pytest.fixture(scope="session")
def stack(world: World, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    with throwaway_database() as database_url:
        work = tmp_path_factory.mktemp("stack")
        with running_stack(world.url, work, database_url) as running:
            yield running


@pytest.fixture(autouse=True)
def healthy_model(world: World) -> None:
    world.model_mode = "ok"
