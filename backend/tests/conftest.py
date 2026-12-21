from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import create_app, ensure_schema_updates, seed_fixed_admin


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Configure an isolated SQLite DB and storage directory for each test."""
    db_path = tmp_path / "test_secure_files.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("MAX_FILE_SIZE_BYTES", "1024")
    get_settings.cache_clear()

    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    ensure_schema_updates(test_engine)
    with TestingSessionLocal() as db:
        seed_fixed_admin(db)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "app": app,
            "session_factory": TestingSessionLocal,
            "storage_dir": storage_dir,
        }

    test_engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(test_env):
    """Return the isolated FastAPI TestClient."""
    return test_env["client"]


def register_and_login(
    client: TestClient,
    username: str,
    email: str,
    password: str = "StrongPass123!",
) -> dict:
    """Helper to register a user and return the login response payload."""
    reg = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text

    login = client.post(
        "/api/auth/login",
        json={"identifier": username, "password": password},
    )
    assert login.status_code == 200, login.text
    return login.json()
