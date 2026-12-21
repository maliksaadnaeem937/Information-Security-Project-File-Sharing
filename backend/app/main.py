from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

import app.models  # noqa: F401  Ensure all ORM models are registered on Base.metadata
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine, get_db
from app.core.security import hash_password
from app.models.user import User
from app.routers import admin, auth, files, logs, permissions, users


def ensure_schema_updates(target_engine) -> None:
    """Apply idempotent column additions for existing local SQLite databases."""
    inspector = inspect(target_engine)
    table_names = set(inspector.get_table_names())

    if "access_logs" in table_names:
        columns = {col["name"] for col in inspector.get_columns("access_logs")}
        if "file_owner_id" not in columns:
            with target_engine.begin() as conn:
                conn.execute(text("ALTER TABLE access_logs ADD COLUMN file_owner_id CHAR(32)"))

    if "users" in table_names:
        columns = {col["name"] for col in inspector.get_columns("users")}
        if "is_active" not in columns:
            with target_engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))


def seed_fixed_admin(db: Session) -> User:
    """Ensure the fixed administrator account exists and stays active."""
    settings = get_settings()
    admin_user = db.scalar(select(User).where(User.username == settings.ADMIN_USERNAME))
    if admin_user is None:
        admin_user = User(
            username=settings.ADMIN_USERNAME,
            email=settings.ADMIN_EMAIL.lower(),
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role="admin",
            is_active=True,
        )
        db.add(admin_user)
        db.commit()
        db.refresh(admin_user)
    else:
        changed = False
        if admin_user.role != "admin":
            admin_user.role = "admin"
            changed = True
        if not admin_user.is_active:
            admin_user.is_active = True
            changed = True
        if changed:
            db.commit()
            db.refresh(admin_user)
    return admin_user


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables, storage directory, and fixed admin account."""
    settings = get_settings()
    _ = settings.resolved_storage_dir
    Base.metadata.create_all(bind=engine)
    ensure_schema_updates(engine)
    with SessionLocal() as db:
        seed_fixed_admin(db)
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="Encrypted file sharing backend with JWT auth, AES-256-GCM, SHA-256 integrity, and ACL schema.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router, prefix=settings.API_PREFIX)
    app.include_router(admin.router, prefix=settings.API_PREFIX)
    app.include_router(users.router, prefix=settings.API_PREFIX)
    app.include_router(files.router, prefix=settings.API_PREFIX)
    app.include_router(permissions.router, prefix=settings.API_PREFIX)
    app.include_router(logs.router, prefix=settings.API_PREFIX)

    @app.get(f"{settings.API_PREFIX}/health", tags=["Health"])
    def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
        """Verify API and database connectivity."""
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}

    return app


app = create_app()
