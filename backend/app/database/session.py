"""Database connection settings, taken from the environment only."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    return url


def session_factory() -> sessionmaker[Session]:
    # pool_pre_ping replaces connections the server has already dropped.
    return sessionmaker(create_engine(database_url(), pool_pre_ping=True))
