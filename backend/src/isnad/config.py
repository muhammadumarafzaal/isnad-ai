"""Central settings, loaded from the repo-root .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = REPO_ROOT / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    groq_api_key: str = ""
    google_api_key: str = ""
    langsmith_api_key: str = ""
    langsmith_project: str = "isnad-ai"
    kaggle_api_token: str = ""

    database_url: str = "postgresql+psycopg://isnad:isnad@localhost:5433/isnad"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None  # Qdrant Cloud
    redis_url: str = "redis://localhost:6380/0"
    jwt_secret: str = "change-me"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    google_client_id: str = ""  # Google OAuth (optional): Identity Services client id
    cors_origins: list[str] = ["http://localhost:3000"]
    cookie_secure: bool = False  # True in production (HTTPS)
    guest_daily_limit: int = 15
    user_daily_limit: int = 200

    # Models (all free tiers). Swappable via .env without code changes.
    llm_main: str = "groq:openai/gpt-oss-120b"
    llm_fast: str = "groq:openai/gpt-oss-20b"
    llm_fallback: str = "google_genai:gemini-2.5-flash"
    llm_judge: str = "google_genai:gemini-2.5-flash"  # different family from generator: less self-bias
    llm_verify: str = "groq:qwen/qwen3.8-27b"  # independent grounding verifier, separate Groq quota
    prompt_guard_model: str = "meta-llama/llama-prompt-guard-2-86m"
    stt_model: str = "whisper-large-v3-turbo"
    embed_model: str = "BAAI/bge-m3"
    rerank_model: str = "BAAI/bge-reranker-v2-m3"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.cookie_secure and (s.jwt_secret == "change-me" or len(s.jwt_secret) < 32):
        raise RuntimeError("JWT_SECRET must be a random string of at least 32 characters in production")
    return s
