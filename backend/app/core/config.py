import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DOTENV_PATH = BACKEND_DIR / ".env"

if "AWS_EC2_METADATA_DISABLED" not in os.environ:
    os.environ["AWS_EC2_METADATA_DISABLED"] = "true"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(DOTENV_PATH), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ENVIRONMENT: str = "development"
    PROJECT_NAME: str = "JAI AI Technical Voice Tutor"
    API_V1_STR: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    ALLOWED_CORS_ORIGINS: str = "http://localhost:3005,http://127.0.0.1:3005,http://localhost:3000"

    # Primary PostgreSQL + pgvector database URLs.
    # For local offline development/tests when PostgreSQL service is unavailable,
    # SQLite URLs are supported automatically with identical schema & exact cosine search.
    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'jai_ai_tutor_dev.sqlite3').as_posix()}"
    TEST_DATABASE_URL: str = "sqlite:///:memory:"

    # Embeddings
    EMBEDDING_PROVIDER: str = "local_hybrid"  # local_hybrid | bedrock_titan_v2
    EMBEDDING_DIM: int = 384
    BEDROCK_EMBEDDING_MODEL_ID: str = "amazon.titan-embed-text-v2:0"

    # Reused Amazon Nova Sonic Voice AI settings & strict cost-safety latches
    USE_MOCK_VOICE: bool = True
    LIVE_TEST_APPROVED: bool = False
    DISABLE_AWS_ACCESS: bool = True
    ENABLE_AUTOMATIC_GREETING: bool = True
    BEDROCK_MODEL_ID: str = "amazon.nova-2-5-sonic"
    BEDROCK_REASONING_MODEL_ID: str = "amazon.nova-2-lite-v1:0"
    AWS_REGION: str = "ap-northeast-1"
    AWS_PROFILE: Optional[str] = None
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    AWS_SESSION_TOKEN: Optional[str] = None

    NOVA_SONIC_VOICE_ID: str = "arjun"
    NOVA_SONIC_TEMPERATURE: float = 0.6
    NOVA_SONIC_TOP_P: float = 0.9
    NOVA_SONIC_MAX_TOKENS: int = 1024
    NOVA_SONIC_INPUT_SAMPLE_RATE: int = 16000
    NOVA_SONIC_OUTPUT_SAMPLE_RATE: int = 24000
    NOVA_SONIC_ENDPOINTING_SENSITIVITY: str = "MEDIUM"
    MAX_CONCURRENT_LIVE_SESSIONS: int = 1
    AWS_BEDROCK_STREAM_MAX_DURATION_SECONDS: int = 360
    MAX_STREAM_RENEWALS: int = 20

    # Step 08.9 Continuous Operating Policy (separate from locked 2-attempt test ledgers)
    VOICE_POLICY_MODE: str = "acceptance"  # acceptance | continuous
    OPERATING_POLICY_ENABLED: bool = False
    OPERATING_MAX_CONCURRENT_SESSIONS: int = 5
    OPERATING_MAX_SESSION_SECONDS: int = 300
    OPERATING_IDLE_TIMEOUT_SECONDS: int = 60
    OPERATING_DAILY_BUDGET_USD: float = 0.50
    OPERATING_MONTHLY_BUDGET_USD: float = 5.00

    DEFAULT_LANGUAGE: str = "en-IN"
    HANDBOOK_DISPLAY_NAME: str = "Technical Handbook"
    SUPPORT_PHONE: str = ""
    SUPPORT_WEBSITE: str = ""

    # Storage paths
    UPLOAD_DIR: str = str(BACKEND_DIR / "storage" / "uploads")
    IMAGE_STORAGE_DIR: str = str(BACKEND_DIR / "storage" / "images")
    LOG_DIR: str = str(BACKEND_DIR / "logs")

    # Step 07 Authentication, Authorization & Transcript Encryption
    # AUTH_ENABLED defaults to False strictly for existing local offline test compatibility;
    # production deployments MUST set AUTH_ENABLED=true with unique env secrets.
    AUTH_ENABLED: bool = False
    JWT_SECRET_KEY: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "ai-tutor-voice-ai"
    JWT_AUDIENCE: str = "ai-tutor-clients"
    JWT_ACCESS_TTL_MINUTES: int = 15
    REFRESH_TOKEN_TTL_DAYS: int = 7
    WS_TICKET_TTL_SECONDS: int = 30
    AUTH_LOGIN_RATE_LIMIT_PER_MIN: int = 10
    ENCRYPTION_MASTER_KEY: Optional[str] = None
    ENCRYPTION_KEY_VERSION: str = "v1"
    SECURE_COOKIES: bool = False

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
if settings.DISABLE_AWS_ACCESS:
    settings.AWS_PROFILE = None
    settings.AWS_ACCESS_KEY_ID = None
    settings.AWS_SECRET_ACCESS_KEY = None
    settings.AWS_SESSION_TOKEN = None
