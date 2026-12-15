"""Shared database connection settings for the API, migrations and worker."""

from __future__ import annotations

from typing import Annotated

from pydantic import BeforeValidator


def _select_driver(value: object) -> object:
    # SQLAlchemy 2.1 defaults to psycopg 3. The platform installs psycopg2.
    if isinstance(value, str) and value.startswith("postgresql://"):
        return value.replace("postgresql://", "postgresql+psycopg2://", 1)
    return value


DatabaseURL = Annotated[str, BeforeValidator(_select_driver)]
