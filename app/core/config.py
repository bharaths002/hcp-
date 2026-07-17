from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Database ---
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/hcp_crm"
    SYNC_DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/hcp_crm"  # used by Alembic only
    CHECKPOINTER_DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/hcp_crm"   # psycopg v3, no dialect suffix

    # --- Groq LLM ---
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-20b"
    GROQ_FALLBACK_MODEL: str = "openai/gpt-oss-120b"

    # --- Mock single rep (no auth in this scope) ---
    MOCK_REP_ID: int = 1
    MOCK_REP_NAME: str = "Rahul Menon"

    # --- App ---
    APP_NAME: str = "AI-First HCP CRM"
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]


settings = Settings()