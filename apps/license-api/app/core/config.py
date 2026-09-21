from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/license_db"
    ADMIN_SECRET_KEY: str = "supersecretkey"
    ADMIN_TOKEN_EXPIRE_MINUTES: int = 60
    TIMESTAMP_TOLERANCE_SECONDS: int = 300
    NONCE_EXPIRY_SECONDS: int = 600
    DEFAULT_GRACE_HOURS: int = 24
    GLOBAL_KILL_SWITCH: bool = False

settings = Settings()
