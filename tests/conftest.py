import os
from collections.abc import Generator

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-with-at-least-32-characters"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app as fastapi_app
from app.models import metadata


def _test_engine():
    test_database_url = os.getenv("TEST_DATABASE_URL")
    if test_database_url:
        parsed_url = make_url(test_database_url)
        if parsed_url.database != "escrow_test":
            raise RuntimeError(
                "TEST_DATABASE_URL must point to a dedicated database named escrow_test"
            )
        return create_engine(test_database_url, pool_pre_ping=True)

    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


def _clear_test_data(engine) -> None:
    if engine.dialect.name == "postgresql":
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE TABLE idempotency_records, audit_logs, "
                    "transactions, balances, users RESTART IDENTITY CASCADE"
                )
            )
        return
    metadata.drop_all(engine)
    metadata.create_all(engine)


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    engine = _test_engine()
    metadata.create_all(engine)
    _clear_test_data(engine)
    test_session_factory = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    fastapi_app.state.test_session_factory = test_session_factory

    def override_get_db():
        with test_session_factory() as db:
            yield db

    fastapi_app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(fastapi_app) as test_client:
            yield test_client
    finally:
        fastapi_app.dependency_overrides.clear()
        _clear_test_data(engine)
        engine.dispose()
