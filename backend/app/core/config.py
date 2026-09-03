import logging
import secrets
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("haggle.config")


class Settings(BaseSettings):

    DATABASE_URL: str = "sqlite:///./sql_app.db"
    TEST_DATABASE_URL: str | None = None

    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str | None = None
    LLM_PROVIDER: str = "groq"  # "groq" | "gemini"

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""

    # Phase 14B: Security & Auth Settings
    ENVIRONMENT: str = "development"  # "development" | "production" | "test"
    DEBUG: bool = True
    JWT_SECRET: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_MINUTES: int = 60
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    REQUIRE_AUTH: bool = False

    # Ephemeral dev-only secret cache
    _ephemeral_dev_secret: str | None = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def sync_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://") and not url.startswith("postgresql+"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    @property
    def effective_jwt_secret(self) -> str:
        if self.ENVIRONMENT == "production":
            if not self.JWT_SECRET or len(self.JWT_SECRET) < 32 or "placeholder" in self.JWT_SECRET.lower() or "change" in self.JWT_SECRET.lower():
                raise ValueError("Production configuration error: JWT_SECRET must be set and at least 32 characters long.")
            return self.JWT_SECRET

        if self.JWT_SECRET:
            return self.JWT_SECRET

        if not self._ephemeral_dev_secret:
            self._ephemeral_dev_secret = secrets.token_urlsafe(32)
            logger.warning("JWT_SECRET not configured. Generated ephemeral development secret.")
        return self._ephemeral_dev_secret

    def validate_production_settings(self) -> None:
        """Enforce strict configuration requirements before starting in production."""
        if self.ENVIRONMENT == "production":
            # 1. Reject SQLite and require PostgreSQL
            if self.sync_database_url.startswith("sqlite"):
                raise ValueError("Production configuration error: SQLite is not permitted in production. A managed PostgreSQL database is required.")
            if not (self.sync_database_url.startswith("postgresql+psycopg://") or self.sync_database_url.startswith("postgresql://")):
                raise ValueError("Production configuration error: A valid PostgreSQL DATABASE_URL is required in production.")

            # 2. JWT Secret must be strong
            _ = self.effective_jwt_secret

            # 3. DEBUG must be false
            if self.DEBUG:
                raise ValueError("Production configuration error: DEBUG must be set to False.")

            # 4. CORS origins must not be wildcard
            origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
            if "*" in origins:
                raise ValueError("Production configuration error: CORS_ORIGINS must not contain wildcard '*' in production.")

            # 5. Razorpay keys must be valid and non-placeholder
            placeholder_keywords = ["placeholder", "your_", "change_in_production", "rzp_test_placeholder"]
            if not self.RAZORPAY_KEY_ID or any(p in self.RAZORPAY_KEY_ID.lower() for p in placeholder_keywords):
                raise ValueError("Production configuration error: Valid RAZORPAY_KEY_ID is required in production.")
            if not self.RAZORPAY_KEY_SECRET or any(p in self.RAZORPAY_KEY_SECRET.lower() for p in placeholder_keywords):
                raise ValueError("Production configuration error: Valid RAZORPAY_KEY_SECRET is required in production.")

            # 6. Warn if neither GROQ_API_KEY nor GEMINI_API_KEY is configured
            has_groq = bool(self.GROQ_API_KEY and not any(p in self.GROQ_API_KEY.lower() for p in placeholder_keywords))
            has_gemini = bool(self.GEMINI_API_KEY and not any(p in self.GEMINI_API_KEY.lower() for p in placeholder_keywords))
            if not has_groq and not has_gemini:
                logger.warning("Production warning: Neither GROQ_API_KEY nor GEMINI_API_KEY is configured. AI-generated explanations will use deterministic fallbacks.")


settings = Settings()