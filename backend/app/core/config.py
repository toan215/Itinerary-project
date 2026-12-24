"""Core configuration for LocalMate v2."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment."""

    # App
    app_env: str = "local"
    app_debug: bool = True

    # Supabase
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    database_url: str

    # Google AI
    google_api_key: str
    
    # Google OAuth
    google_client_id: str
    jwt_secret: str

    # MegaLLM (OpenAI-compatible)
    megallm_api_key: str | None = None
    megallm_base_url: str = "https://ai.megallm.io/v1"

    # Default model configs (can be overridden per request)
    default_gemini_model: str = "gemini-3.6-flash"
    # Tried in order when the model above fails or is slow (comma separated)
    gemini_fallback_models: str = "gemini-3.8-flash"
    # A model with no answer after this long gets the next one started beside it
    llm_hedge_seconds: float = 8.0
    # All models together, for one chat request
    llm_total_timeout_seconds: float = 45.0

    # OpenRouter's models are tried between the Gemini ones; off without a key
    openrouter_api_key: str | None = None
    openrouter_models: str = (
        "z-ai/glm-5.3:free,nvidia/nemotron-3.5-lightning:free,google/gemma-4-26b-a4b-it:free"
    )
    # AI answers per day (Vietnam time): for one caller, and for everyone together
    ai_daily_limit_per_user: int = 5
    ai_daily_limit_total: int = 30

    default_megallm_model: str = "deepseek-ai/deepseek-v3.1-terminus"
    embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 768

    # Web origins allowed to call the API, comma separated
    cors_origins: str = "http://localhost:5173"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

