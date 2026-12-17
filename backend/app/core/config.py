"""Application configuration using Pydantic Settings"""

import os
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["gemini", "anthropic"]
AnthropicEffort = Literal["low", "medium", "high", "xhigh", "max"]


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # Application Configuration
    app_name: str = "LangChain Chatbot API"
    app_env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000

    # CORS Configuration
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Supabase Configuration (default empty so app starts without .env; required for auth)
    supabase_url: str = ""
    supabase_key: str = ""
    # Verifies access tokens locally (HS256). Leave empty for projects on asymmetric
    # signing keys: tokens are then checked against the project's JWKS.
    supabase_jwt_secret: str = ""

    # LLM provider that runs the agent: "gemini" or "anthropic"
    llm_provider: LLMProvider = "gemini"

    # Google Gemini Configuration (required when llm_provider == "gemini")
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Anthropic Configuration (used when llm_provider == "anthropic").
    # If anthropic_api_key is empty, the SDK falls back to its own credential
    # resolution (ANTHROPIC_API_KEY in the process env, or an `ant auth login` profile).
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-5"
    # Thinking depth / token spend. Claude Opus 5.5 defaults to "medium"; set it explicitly.
    anthropic_effort: AnthropicEffort = "medium"
    anthropic_max_tokens: int = 64000
    # Server-side refusal fallback: on a safety-classifier decline the API re-runs
    # the request on a fallback model it picks ("default" routing).
    anthropic_refusal_fallback: bool = True

    # Tavily API Configuration (default empty; required for web search tool)
    tavily_api_key: str = ""
    tavily_timeout_seconds: int = 30
    tavily_max_results: int = 5
    tavily_search_depth: str = "basic"  # basic | advanced (advanced uses more credits)
    # Optional HTTP(S) proxy for Tavily (e.g. VPN proxy to avoid region blocks). Example: http://127.0.0.1:8080
    tavily_http_proxy: str = ""
    tavily_https_proxy: str = ""

    # Google Trends MCP Configuration
    mcp_url: str = "http://google-trends-mcp:8080"
    mcp_timeout: int = 30
    # Optional: Bearer token for MCP server auth (e.g. "Bearer <token>"). Empty = no header.
    mcp_auth_header: str = ""

    # Messages one user may send per minute (per API instance); 0 disables the limit
    chat_rate_limit_per_minute: int = 20

    # Agent Configuration
    agent_max_iterations: int = 10
    agent_timeout_seconds: int = 60

    # Logging: level, and "text" (readable, for development) or "json" (one object per line)
    log_level: str = "INFO"
    log_format: Literal["text", "json"] = "text"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        """Convert CORS origins string to list"""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def llm_configured(self) -> bool:
        """Whether the selected LLM provider has credentials configured."""
        if self.llm_provider == "anthropic":
            # The SDK also reads these from the process environment.
            return bool(
                self.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
            )
        return bool(self.gemini_api_key)


# Global settings instance
settings = Settings()
