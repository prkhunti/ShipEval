"""Make PostgreSQL driver selection independent of SQLAlchemy defaults."""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter

from packages.database import DatabaseURL


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://db/name", "postgresql+psycopg2://db/name"),
        ("postgresql+psycopg2://db/name", "postgresql+psycopg2://db/name"),
        ("sqlite:///example.db", "sqlite:///example.db"),
    ],
)
def test_database_url(url, expected):
    assert TypeAdapter(DatabaseURL).validate_python(url) == expected
