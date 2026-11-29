"""Database tests use a real Postgres and are skipped without it.

TEST_DATABASE_URL, for example `postgresql://postgres:<password>@127.0.0.1:5433/scd` after
`docker compose up -d postgres`. Each test gets its own schema.
"""

import os
import uuid
from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient

from src.cache import MemoryCache
from src.database import Database
from src.main import create_app
from src.repositories import Repository

URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture
def database() -> Iterator[Database]:
    if not URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    schema = f"test_{uuid.uuid4().hex}"
    try:
        yield Database(URL, schema=schema)
    finally:
        with psycopg.connect(URL, autocommit=True) as admin:
            admin.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE".encode())


@pytest.fixture
def client(database: Database) -> TestClient:
    return TestClient(create_app(Repository(database), MemoryCache()))
