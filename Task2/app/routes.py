"""Flask REST endpoints and UI route for the AI Recipe Assistant."""

from __future__ import annotations

from flask import Blueprint, Flask, current_app, jsonify, render_template, request

from app.config import Config
from app.history import ConversationStore
from app.llm_client import LLMClientError, RecipeAssistantLLM
from app.prompts import build_messages
from app.validators import ValidationError, validate_chat_request, validate_session_id

assistant_bp = Blueprint("assistant", __name__)


def _error_response(
    status_code: int,
    error_code: str,
    message: str,
    details: dict[str, str] | None = None,
):
    body: dict[str, object] = {
        "status": "error",
        "error": {
            "code": error_code,
            "message": message,
        },
    }
    if details:
        body["error"]["details"] = details
    return jsonify(body), status_code


@assistant_bp.get("/")
def index():
    """Render the interactive AI Recipe Assistant web prototype."""
    config: Config = current_app.config["ASSISTANT_CONFIG"]
    return render_template(
        "index.html",
        model_name=config.openai_model,
        api_key_configured=config.is_api_key_configured,
        mock_mode=config.use_mock_llm,
    )


@assistant_bp.get("/health")
def health():
    """Return service readiness without exposing secret credentials."""
    config: Config = current_app.config["ASSISTANT_CONFIG"]
    return jsonify(
        {
            "status": "ok",
            "model": config.openai_model,
            "api_key_configured": config.is_api_key_configured,
            "mock_mode": config.use_mock_llm,
        }
    )


@assistant_bp.post("/api/chat")
def chat():
    """Validate cooking request, build context, call GPT-4o-mini, return JSON."""
    config: Config = current_app.config["ASSISTANT_CONFIG"]
    history_store: ConversationStore = current_app.config["HISTORY_STORE"]
    llm_client: RecipeAssistantLLM = current_app.config["LLM_CLIENT"]

    payload = request.get_json(silent=True)
    if payload is None:
        return _error_response(
            400,
            "invalid_json",
            "Request body must contain valid JSON with Content-Type: application/json.",
        )

    try:
        validated = validate_chat_request(
            payload,
            max_message_length=config.max_message_length,
        )
    except ValidationError as exc:
        return _error_response(400, "validation_error", exc.message, exc.details)

    history = history_store.get_history(validated.session_id)
    messages = build_messages(validated, history)

    try:
        assistant_data = llm_client.generate(messages, validated)
    except LLMClientError as exc:
        return _error_response(exc.status_code, exc.error_code, exc.message)

    summary_for_history = (
        f"[{assistant_data['response_type']}] {assistant_data['title']}: "
        f"{assistant_data['summary']}"
    )
    updated_history = history_store.append_turn(
        validated.session_id,
        validated.message,
        summary_for_history,
    )

    return (
        jsonify(
            {
                "status": "success",
                "session_id": validated.session_id,
                "model": "mock-gpt-4o-mini" if config.use_mock_llm else config.openai_model,
                "context_turns": len(updated_history) // 2,
                "data": assistant_data,
            }
        ),
        200,
    )


@assistant_bp.get("/api/history/<session_id>")
def get_history(session_id: str):
    """Return stored conversation history for a session."""
    try:
        clean_id = validate_session_id(session_id)
    except ValidationError as exc:
        return _error_response(400, "validation_error", exc.message, exc.details)

    history_store: ConversationStore = current_app.config["HISTORY_STORE"]
    history = history_store.get_history(clean_id)
    return jsonify(
        {
            "status": "success",
            "session_id": clean_id,
            "turns": len(history) // 2,
            "messages": history,
        }
    )


@assistant_bp.delete("/api/history/<session_id>")
def clear_history(session_id: str):
    """Clear stored conversation history for a session."""
    try:
        clean_id = validate_session_id(session_id)
    except ValidationError as exc:
        return _error_response(400, "validation_error", exc.message, exc.details)

    history_store: ConversationStore = current_app.config["HISTORY_STORE"]
    cleared = history_store.clear_session(clean_id)
    return jsonify(
        {
            "status": "success",
            "session_id": clean_id,
            "cleared": cleared,
        }
    )


def register_error_handlers(app: Flask) -> None:
    """Ensure unexpected HTTP errors return consistent JSON payloads for /api routes."""

    @app.errorhandler(404)
    def not_found(_err):
        if request.path.startswith("/api/"):
            return _error_response(404, "not_found", "API endpoint not found.")
        return "Not Found", 404

    @app.errorhandler(405)
    def method_not_allowed(_err):
        if request.path.startswith("/api/"):
            return _error_response(
                405,
                "method_not_allowed",
                "HTTP method is not allowed for this endpoint.",
            )
        return "Method Not Allowed", 405
