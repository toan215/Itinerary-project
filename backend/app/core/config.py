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
    # Tried in order when the model above is down or silent (comma separated)
    gemini_fallback_models: str = "gemini-3.8-flash,gemini-3.7-flash"
    llm_timeout_seconds: float = 10.0
    # All models together, for one chat request
    llm_total_timeout_seconds: float = 45.0
    # Part of that total Gemini leaves for OpenRouter
    openrouter_reserve_seconds: float = 15.0

    # OpenRouter answers when no Gemini model does; off without a key
    openrouter_api_key: str | None = None
    openrouter_models: str = (
        "google/gemma-4-31b-it:free,z-ai/glm-5.3:free,nvidia/nemotron-3-ultra-550b-a55b:free"
    )
    default_megallm_model: str = "deepseek-ai/deepseek-v3.1-terminus"
    embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 768

    # Web origins allowed to call the API, comma separated
    cors_origins: str = "http://localhost:5173"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

