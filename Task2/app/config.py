"""Application configuration loaded securely from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _parse_bool(value: str | None, default: bool = False) -> bool:
    """Parse common boolean environment variable strings."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, minimum: int = 1) -> int:
    """Parse an integer environment variable with a safe minimum bound."""
    if value is None:
        return default
    try:
        parsed = int(value)
        return max(parsed, minimum)
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    """Central configuration for the AI Recipe Assistant Flask application."""

    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: int = 30
    flask_env: str = "development"
    flask_debug: bool = False
    flask_host: str = "127.0.0.1"
    flask_port: int = 5000
    max_history_turns: int = 10
    max_message_length: int = 1500
    use_mock_llm: bool = False

    @classmethod
    def from_env(cls) -> "Config":
        """Build configuration from current process environment variables."""
        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
            openai_timeout_seconds=_parse_int(os.getenv("OPENAI_TIMEOUT_SECONDS"), 30, minimum=5),
            flask_env=os.getenv("FLASK_ENV", "development").strip() or "development",
            flask_debug=_parse_bool(os.getenv("FLASK_DEBUG"), default=False),
            flask_host=os.getenv("FLASK_HOST", "127.0.0.1").strip() or "127.0.0.1",
            flask_port=_parse_int(os.getenv("FLASK_PORT"), 5000, minimum=1),
            max_history_turns=_parse_int(os.getenv("MAX_HISTORY_TURNS"), 10, minimum=1),
            max_message_length=_parse_int(os.getenv("MAX_MESSAGE_LENGTH"), 1500, minimum=50),
            use_mock_llm=_parse_bool(os.getenv("USE_MOCK_LLM"), default=False),
        )

    @property
    def is_api_key_configured(self) -> bool:
        """Return True when a non-placeholder OpenAI API key is set."""
        return bool(
            self.openai_api_key
            and self.openai_api_key != "your_openai_api_key_here"
        )
