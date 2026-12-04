"""Flask application factory for the AI Recipe Assistant."""

from __future__ import annotations

from pathlib import Path

from flask import Flask

from app.config import Config
from app.history import ConversationStore
from app.llm_client import RecipeAssistantLLM
from app.routes import assistant_bp, register_error_handlers


def create_app(
    config: Config | None = None,
    llm_client: RecipeAssistantLLM | None = None,
) -> Flask:
    """Create and configure the Flask application instance."""
    resolved_config = config or Config.from_env()
    root_dir = Path(__file__).resolve().parent.parent

    app = Flask(
        __name__,
        template_folder=str(root_dir / "templates"),
        static_folder=str(root_dir / "static"),
    )

    app.config["ASSISTANT_CONFIG"] = resolved_config
    app.config["HISTORY_STORE"] = ConversationStore(
        max_turns=resolved_config.max_history_turns
    )
    app.config["LLM_CLIENT"] = llm_client or RecipeAssistantLLM(resolved_config)

    app.register_blueprint(assistant_bp)
    register_error_handlers(app)
    return app
