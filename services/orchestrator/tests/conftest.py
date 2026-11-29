from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from tests_support import Client, World, client_for, settings_for

from src.config import Settings


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return settings_for(tmp_path / "config")


@pytest_asyncio.fixture
async def client(world: World, settings: Settings) -> AsyncIterator[Client]:
    async with client_for(world, settings) as value:
        yield value
