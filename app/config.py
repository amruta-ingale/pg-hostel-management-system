"""Application configuration settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration loaded from environment variables or defaults."""

    app_name: str = "PG/Hostel Management System"
    database_url: str = "sqlite:///./pg_hostel.db"
    secret_key: str = "change-this-secret-key-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    default_admin_name: str = "Hostel Admin"
    default_admin_email: str = "admin@pghostel.local"
    default_admin_password: str = "Admin@123"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
