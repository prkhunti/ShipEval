from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from apps.api.config import settings
from apps.api.dependencies.db import Base, get_db
from apps.api.main import app

# These fixtures truncate every mapped table. Only use the disposable test service.
_url = make_url(settings.database_url)
if (_url.host, _url.database) != ("test-db", "shipeval_test"):
    raise pytest.UsageError("Integration tests require the isolated test-db. Run make test.")

engine_test = create_engine(settings.database_url, pool_pre_ping=True)
TestingSession = sessionmaker(bind=engine_test, autocommit=False, autoflush=False)


def override_get_db() -> Generator[Session, None, None]:
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session", autouse=True)
def init_db() -> Generator[None, None, None]:
    Base.metadata.create_all(bind=engine_test, checkfirst=True)
    yield


@pytest.fixture(autouse=True)
def setup_db() -> Generator[None, None, None]:
    app.dependency_overrides[get_db] = override_get_db
    with engine_test.begin() as conn:
        table_names = [table.name for table in reversed(Base.metadata.sorted_tables)]
        if table_names:
            joined = ", ".join(f'"{name}"' for name in table_names)
            conn.execute(text(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE"))
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client
