from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_environment: str = "local"
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash"
    grill_llm_model: str = "gemini-3.5-flash"
    embedding_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    gemini_api_key: str = ""

    llm_router_enabled: bool = False
    llm_router_default_target: str = "main"
    llm_router_targets: dict[str, str] = {
        "main": "gemini:gemini-3.5-flash",
        "cheap": "mistral:mistral-small-latest",
        "reasoning": "mistral:mistral-large-latest",
    }
    llm_router_routes: dict[str, str] = {
        "writer": "main",
        "reviewer": "reasoning",
        "corrector": "main",
        "summarizer": "cheap",
        "grill": "reasoning",
        "outline": "cheap",
        "assertion_extraction": "cheap",
        "linguistic": "cheap",
        "default": "main",
    }
    kimi_api_key: str = ""
    kimi_base_url: str = "https://api.moonshot.ai/v1"
    minimax_api_key: str = ""
    minimax_base_url: str = "https://api.minimax.io/v1"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    mistral_api_key: str = ""
    mistral_base_url: str = "https://api.mistral.ai/v1"
    database_url: str = "postgresql://book_loop:book_loop@localhost:5432/book_loop"
    database_pool_min_size: int = 1
    database_pool_max_size: int = 10
    database_pool_timeout_seconds: float = 30.0
    database_pool_metrics_interval_seconds: float = 60.0
    max_retries: int = 3
    review_threshold: int = 7
    linguistic_checker: str = "disabled"
    language_tool_url: str = "http://localhost:8010"
    linguistic_language: str = "fr"
    spacy_model: str = "fr_core_news_sm"
    auth_secret_key: str = ""
    auth_session_ttl_seconds: int = 7 * 24 * 3600
    auth_cookie_secure: bool = False
    auth_cookie_samesite: str = "lax"
    auth_login_rate_limit: int = 5
    auth_login_rate_window_seconds: int = 900
    auth_login_ip_rate_limit: int = 5
    auth_login_ip_rate_window_seconds: int = 900
    auth_register_rate_limit: int = 10
    auth_register_rate_window_seconds: int = 900
    cors_allowed_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_creator_monthly_price_id: str = ""
    stripe_creator_yearly_price_id: str = ""
    stripe_pro_monthly_price_id: str = ""
    stripe_pro_yearly_price_id: str = ""
    stripe_success_url: str = "http://localhost:3000/billing/success"
    stripe_cancel_url: str = "http://localhost:3000/pricing"
    stripe_portal_return_url: str = "http://localhost:3000/studio"

    @model_validator(mode="after")
    def validate_auth_security(self) -> "Settings":
        environment = self.app_environment.strip().lower()
        if self.auth_session_ttl_seconds <= 0:
            raise ValueError("AUTH_SESSION_TTL_SECONDS must be positive")
        if self.auth_cookie_samesite not in {"lax", "strict", "none"}:
            raise ValueError("AUTH_COOKIE_SAMESITE must be lax, strict, or none")
        if environment not in {"local", "test"}:
            if len(self.auth_secret_key) < 32:
                raise ValueError("AUTH_SECRET_KEY must contain at least 32 characters outside local and test environments")
            if not self.auth_cookie_secure:
                raise ValueError("AUTH_COOKIE_SECURE must be enabled outside local and test environments")
        return self
