import base64
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEV_JWT_DEFAULT = "dev-only-jwt-secret-key-replace-in-production-32bytes"
DEV_MASTER_KEY_DEFAULT = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Secure File Sharing System"
    ENVIRONMENT: str = "development"
    API_PREFIX: str = "/api"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'secure_files.db').as_posix()}"

    JWT_SECRET_KEY: str = DEV_JWT_DEFAULT
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    FILE_MASTER_KEY: str = DEV_MASTER_KEY_DEFAULT

    STORAGE_DIR: str = "../storage"
    MAX_FILE_SIZE_BYTES: int = 25 * 1024 * 1024
    ALLOWED_EXTENSIONS: set[str] = {
        ".pdf",
        ".txt",
        ".csv",
        ".json",
        ".md",
        ".png",
        ".jpg",
        ".jpeg",
        ".docx",
        ".xlsx",
        ".zip",
    }
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    ADMIN_USERNAME: str = "sysadmin"
    ADMIN_EMAIL: str = "sysadmin@securevault.local"
    ADMIN_PASSWORD: str = "Admin@SecureVault2026!"

    @field_validator("FILE_MASTER_KEY")
    @classmethod
    def validate_master_key(cls, value: str) -> str:
        """Ensure FILE_MASTER_KEY is valid base64 representing 32 bytes (256 bits)."""
        try:
            raw = base64.b64decode(value, validate=True)
        except Exception as exc:
            raise ValueError("FILE_MASTER_KEY must be valid base64") from exc
        if len(raw) != 32:
            raise ValueError("FILE_MASTER_KEY must decode to exactly 32 bytes (256 bits)")
        return value

    @property
    def master_key_bytes(self) -> bytes:
        """Return the decoded 32-byte master key."""
        return base64.b64decode(self.FILE_MASTER_KEY)

    @property
    def resolved_storage_dir(self) -> Path:
        """Return an absolute Path to the encrypted file storage directory."""
        path = Path(self.STORAGE_DIR)
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def validate_production_secrets(self) -> None:
        """Fail fast if production runs with development placeholder keys."""
        if self.ENVIRONMENT.lower() == "production":
            if self.JWT_SECRET_KEY == DEV_JWT_DEFAULT or len(self.JWT_SECRET_KEY) < 32:
                raise RuntimeError("Production requires a strong, unique JWT_SECRET_KEY (>= 32 chars)")
            if self.FILE_MASTER_KEY == DEV_MASTER_KEY_DEFAULT:
                raise RuntimeError("Production requires a unique FILE_MASTER_KEY")


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    settings = Settings()
    settings.validate_production_secrets()
    return settings
