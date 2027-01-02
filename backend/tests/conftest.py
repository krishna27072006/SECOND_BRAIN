import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import settings
from app.database import engine, get_db
from app.dependencies import limiter
from app.main import app

AUTH = "/api/v1/auth"
WORK = "/api/v1/workspaces"


@pytest.fixture()
def client(monkeypatch, tmp_path):
    from sqlalchemy.orm import sessionmaker

    from app import ingestion

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "supadata_request_limit", 0)
    monkeypatch.setattr(settings, "graph_auto", False)
    limiter.reset()
    with engine.connect() as conn:
        transaction = conn.begin()
        monkeypatch.setattr(
            ingestion,
            "sessions",
            sessionmaker(
                conn, join_transaction_mode="create_savepoint", expire_on_commit=False
            ),
        )

        def isolated():
            with Session(
                conn, join_transaction_mode="create_savepoint", expire_on_commit=False
            ) as db:
                yield db

        app.dependency_overrides[get_db] = isolated
        try:
            with TestClient(
                app,
                base_url="https://testserver",
                headers={"origin": settings.app_origin},
            ) as api:
                yield api
        finally:
            app.dependency_overrides.clear()
            transaction.rollback()


@pytest.fixture(autouse=True)
def fresh_provider_health(monkeypatch):
    from app.ai import routing

    monkeypatch.setattr(
        routing, "health", {k: routing.Health() for k in routing.health}
    )
