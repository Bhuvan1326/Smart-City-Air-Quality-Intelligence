from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_SECRET_KEY = "changeme-in-production-min-32-chars-long"
_KNOWN_INSECURE_SECRET_KEYS = {
    _INSECURE_DEFAULT_SECRET_KEY,
    "changeme-in-production-min-32-chars",
    "changeme-generate-a-secure-32-char-secret-key",
}
_MIN_SECRET_KEY_LENGTH = 32

BASE_DIR = Path(__file__).resolve().parents[2]
_DEFAULT_MODEL_REGISTRY_PATH = str(BASE_DIR / "ml_models")
_DEFAULT_ENERGY_CSV_PATH = str(BASE_DIR / "data" / "energy_data.csv")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    APP_NAME: str = "Urban Air Quality Intelligence Platform"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://airuser:airpass@localhost:5432/airquality"
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 40

    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL_SECONDS: int = 300

    SECRET_KEY: str = "changeme-in-production-min-32-chars-long"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:3001"]

    OPENWEATHER_API_KEY: str = ""
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"

    ANTHROPIC_API_KEY: str = ""

    NUGEN_API_KEY: str = ""
    NUGEN_BASE_URL: str = "https://api.nugen.in"
    NUGEN_ALIGNED_MODEL_ID: str = ""
    NUGEN_TIMEOUT_SECONDS: float = 30.0
    SENTINEL_HUB_CLIENT_ID: str = ""
    SENTINEL_HUB_CLIENT_SECRET: str = ""
    SENTINEL_HUB_TOKEN_URL: str = (
        "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    )
    SENTINEL_HUB_BASE_URL: str = "https://sh.dataspace.copernicus.eu"

    NASA_FIRMS_MAP_KEY: str = ""
    NASA_FIRMS_BASE_URL: str = "https://firms.modis.gov/api"
    SATELLITE_FETCH_ENABLED: bool = True
    OPENAQ_API_KEY: str = ""
    OPENAQ_BASE_URL: str = "https://api.openaq.org/v3"

    TRAFFIC_PROVIDER: str = ""
    TRAFFIC_CSV_PATH: str = ""

    ENERGY_PROVIDER: str = "auto"
    ENERGY_API_KEY: str = ""
    ENERGY_BASE_URL: str = "https://api.electricitymap.org/v3"
    ENERGY_CSV_PATH: str = _DEFAULT_ENERGY_CSV_PATH

    OPENAQ_RATE_LIMIT_PER_MINUTE: int = 45
    OPENAQ_RATE_LIMIT_PER_HOUR: int = 1700
    OPENAQ_RATE_LIMIT_SAFETY_MARGIN: int = 3
    OPENAQ_RATE_LIMIT_ENABLED: bool = True
    OPENAQ_INDIA_DISCOVERY_INTERVAL_SECONDS: int = 21600
    OPENAQ_INDIA_DISCOVERY_MAX_PAGES: int = 100
    OPENAQ_INDIA_DISCOVERY_PAGE_SIZE: int = 1000
    OPENAQ_INDIA_INGEST_BATCH_SIZE: int = 20
    OPENAQ_INDIA_INGEST_INTERVAL_SECONDS: int = 300
    OPENAQ_MAX_CONCURRENT_REQUESTS: int = 4

    PUNE_LIVE_RERESOLUTION_STALE_HOURS: int = 24

    RATE_LIMIT_PER_MINUTE: int = 60
    RATE_LIMIT_PER_HOUR: int = 1000
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH_FALLBACK_PER_MINUTE: int = 10
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_WINDOW_SECONDS: int = 900

    MODEL_REGISTRY_PATH: str = _DEFAULT_MODEL_REGISTRY_PATH
    FORECAST_HORIZON_HOURS: int = 72
    GRID_RESOLUTION_KM: float = 1.0

    FIREBASE_PROJECT_ID: str = ""
    FIREBASE_CREDENTIALS_JSON: str = (
        ""
    )

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_ADDRESS: str = "alerts@urban-air-quality.local"
    SMTP_USE_TLS: bool = True

    TWILIO_ENABLED: bool = False
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""
    TWILIO_MESSAGING_SERVICE_SID: str = ""
    TWILIO_VOICE_CALLER_ID: str = ""
    TWILIO_STATUS_CALLBACK_URL: str = ""
    NOTIFICATIONS_ENABLED: bool = True

    MEDIA_ROOT: str = "./media"
    MEDIA_URL_PREFIX: str = "/media"
    FORECAST_ALIGN_FEATURES_TO_ORIGIN: bool = False

    MEDIA_SIGNED_URL_TTL_SECONDS: int = 300
    MAX_EVIDENCE_PHOTO_MB: float = 8.0

    DRONE_MAX_FLIGHT_MINUTES: int = 22
    DRONE_CRUISE_SPEED_MPS: float = 8.0
    DRONE_CAMERA_SWATH_METERS: float = 60.0
    DRONE_NO_FLY_BUFFER_METERS: float = 500.0

    SUPPORTED_CITIES: list[str] = [
        "Pune",
        "Mumbai",
        "Delhi",
        "Bengaluru",
        "Chennai",
        "Kolkata",
    ]

    AGENT_MAX_RETRIES: int = 3
    AGENT_TIMEOUT_SECONDS: int = 30

    SEED_DEMO_USERS: bool | None = None

    DEMO_USER_PASSWORD: str = ""
    DEMO_USER_PASSWORD_MIN_LENGTH: int = 12

    ENABLE_API_DOCS: bool | None = None

    @property
    def api_docs_enabled(self) -> bool:
        if self.ENABLE_API_DOCS is not None:
            return self.ENABLE_API_DOCS
        return not self.is_production

    @field_validator("SEED_DEMO_USERS", "ENABLE_API_DOCS", mode="before")
    @classmethod
    def _empty_seed_flag_is_auto(cls, v):
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @property
    def demo_user_password_valid(self) -> bool:
        return len(self.DEMO_USER_PASSWORD) >= self.DEMO_USER_PASSWORD_MIN_LENGTH

    METRICS_TOKEN: str = ""

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def should_seed_demo_users(self) -> bool:
        if self.SEED_DEMO_USERS is not None:
            return self.SEED_DEMO_USERS
        return not self.is_production

    @property
    def sync_database_url(self) -> str:
        return self.DATABASE_URL.replace("+asyncpg", "")

    @model_validator(mode="after")
    def _fall_back_to_default_for_blank_urls(self) -> "Settings":
        """An empty value in .env (e.g. `OPEN_METEO_BASE_URL=`) is loaded by
        pydantic-settings as the literal empty string, which — being
        "explicitly set" — overrides the class default above. An empty base
        URL breaks the integration outright, so treat blank as "not set"
        and fall back to the documented default instead of failing.
        """
        defaults = type(self).model_fields
        for field_name in ("OPEN_METEO_BASE_URL", "OPENAQ_BASE_URL"):
            value = getattr(self, field_name)
            if isinstance(value, str) and value.strip() == "":
                setattr(self, field_name, defaults[field_name].default)
        return self

    @model_validator(mode="after")
    def _sanitize_openaq_credentials(self) -> "Settings":
        """`docker-compose.yml` passes this through as
        `OPENAQ_API_KEY=${OPENAQ_API_KEY:-}`, sourced from a `.env` file
        that a person may have hand-edited. Unlike a shell, neither `.env`
        interpolation nor Docker Compose's own `.env` parsing strips
        `"..."` / `'...'` quoting around a value — `OPENAQ_API_KEY="abcd"`
        in `.env` produces a literal value of `"abcd"`, quote characters
        included. That key is then sent verbatim as the `X-API-Key`
        header, which OpenAQ rejects wholesale with 401 — indistinguishable
        from "no key configured" except that `is_configured()` (a bare
        truthiness check) still reports it as set, since the corrupted
        string is non-empty. Strip whitespace and one layer of matching
        surrounding quotes before the key is ever used, so a quoting slip
        in `.env` can't silently turn into an authentication failure.
        """
        for field_name in ("OPENAQ_API_KEY", "OPENAQ_BASE_URL"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                continue
            cleaned = value.strip()
            if (
                len(cleaned) >= 2
                and cleaned[0] == cleaned[-1]
                and cleaned[0]
                in (
                    '"',
                    "'",
                )
            ):
                cleaned = cleaned[1:-1].strip()
            if cleaned != value:
                setattr(self, field_name, cleaned)
        return self

    @model_validator(mode="after")
    def _forbid_insecure_secret_key_in_production(self) -> "Settings":
        """Fail fast, not silently. A JWT-signing key left empty, too
        short, or at any of its known placeholder values in production
        means anyone can forge a valid access token for any user — this
        must never boot quietly.
        """
        if not self.is_production:
            return self

        stripped = self.SECRET_KEY.strip()
        if not stripped:
            raise ValueError(
                "SECRET_KEY is missing while ENVIRONMENT=production. Set a "
                "real, unique SECRET_KEY (min 32 random characters) before "
                "starting in production."
            )
        if stripped in _KNOWN_INSECURE_SECRET_KEYS:
            raise ValueError(
                "SECRET_KEY is still an insecure placeholder default while "
                "ENVIRONMENT=production. Set a real, unique SECRET_KEY "
                "(min 32 random characters) before starting in production."
            )
        if len(stripped) < _MIN_SECRET_KEY_LENGTH:
            raise ValueError(
                f"SECRET_KEY is too short while ENVIRONMENT=production "
                f"({len(stripped)} chars, minimum {_MIN_SECRET_KEY_LENGTH}). "
                "Set a real, unique SECRET_KEY before starting in production."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
