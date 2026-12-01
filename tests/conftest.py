"""Shared pytest fixtures for NexusCRM AI API and integration tests."""

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Point default test engine away from external Postgres before importing app.main
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_bootstrap.db")
os.environ.setdefault("ENVIRONMENT", "test")

from app.database.seed_rbac import seed_roles_and_permissions
from app.database.session import Base, build_engine, get_db
from app.database.views import create_views
from app.main import app


@pytest.fixture()
def test_db(tmp_path):
    """Create a fresh isolated database with all 19 tables, 6 views, and RBAC roles."""
    db_path = tmp_path / "nexus_test.db"
    test_engine = build_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=test_engine)
    create_views(test_engine)
    TestSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestSession() as db:
        seed_roles_and_permissions(db)

    def _override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    yield test_engine, TestSession
    app.dependency_overrides.clear()
    test_engine.dispose()


@pytest.fixture()
def client(test_db):
    """Return a FastAPI TestClient wired to the isolated test database."""
    with TestClient(app) as c:
        yield c
