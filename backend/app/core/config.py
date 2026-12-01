"""Central configuration: everything comes from environment variables (or the .env file).

No other module reads os.environ directly. This keeps configuration typed,
validated at startup and easy to switch between local, Docker and production.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Looks for .env at the monorepo root (when running from backend/) or in the current folder.
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "local"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://analista:analista@localhost:5432/analista_b3"
    rabbitmq_url: str = "amqp://analista:analista@localhost:5672//"

    s3_endpoint_url: str = "http://localhost:8333"
    s3_access_key: str = "analista"
    s3_secret_key: str = "analista-secret"
    s3_bucket: str = "cvm-documents"

    gemini_api_key: str | None = None

    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.0

    @property
    def is_local(self) -> bool:
        return self.app_env == "local"


@lru_cache
def get_settings() -> Settings:
    """Reads the configuration once and reuses it (cached)."""
    return Settings()
