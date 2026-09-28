from pydantic_settings import BaseSettings, SettingsConfigDict

# Values that must never reach production. `main.py` logs a loud warning at
# startup if the admin secret is still one of these.
WEAK_ADMIN_SECRETS = frozenset(
    {
        "supersecretkey",
        "supersecretkey-change-in-production",
        "change-this-to-a-secure-random-secret-in-production",
        "test-secret-key-for-ci",
        "test-key",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/license_db"
    ADMIN_SECRET_KEY: str = "supersecretkey"
    ADMIN_TOKEN_EXPIRE_MINUTES: int = 60
    TIMESTAMP_TOLERANCE_SECONDS: int = 300
    NONCE_EXPIRY_SECONDS: int = 600
    DEFAULT_GRACE_HOURS: int = 24
    GLOBAL_KILL_SWITCH: bool = False

    # --- Admin bootstrap -------------------------------------------------
    # POST /admin/auth/register creates the very first admin. Left open it lets
    # whoever reaches it first own the platform, so it is off unless you opt in
    # (scripts/seed_admin.py is the normal way to create the first admin).
    ALLOW_ADMIN_REGISTER: bool = False

    # --- HTTP surface ----------------------------------------------------
    # Interactive docs advertise the whole API surface; enabled for local dev,
    # switched off by docker-compose.yml for production deployments.
    ENABLE_API_DOCS: bool = True
    # Comma-separated list of allowed browser origins.
    CORS_ORIGINS: str = "http://localhost:5173"

    # --- Copier -----------------------------------------------------------
    # Shared secret a master presents when publishing trade signals. Empty means
    # the publish endpoint refuses everything, so a deployment that forgets to set
    # it fails closed instead of accepting forged entries from the internet.
    COPIER_MASTER_KEY: str = ""
    # Signals older than this are pruned. Short on purpose: a slave returning
    # after a long outage must not replay stale entries into the market.
    COPIER_RETENTION_MINUTES: int = 30

    # --- Login throttling ------------------------------------------------
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_SECONDS: int = 60
    LOGIN_MAX_LOCKOUT_SECONDS: int = 900
    # A single source is allowed this many failures per window before it is
    # throttled, independently of the per-account limit above.
    LOGIN_MAX_ATTEMPTS_PER_IP: int = 20

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
