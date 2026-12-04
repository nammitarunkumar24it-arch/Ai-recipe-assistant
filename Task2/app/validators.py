"""Request validation for incoming cooking assistant JSON payloads."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

ALLOWED_MODES = frozenset(
    {"auto", "recipe", "guidance", "substitution", "meal_suggestion"}
)
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class ValidationError(Exception):
    """Raised when an incoming API request fails schema or field validation."""

    def __init__(self, message: str, details: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


@dataclass(frozen=True)
class ChatRequest:
    """Normalized cooking request extracted from validated client JSON."""

    message: str
    session_id: str = "default"
    mode: str = "auto"
    dietary_preferences: list[str] = field(default_factory=list)
    servings: int | None = None


def validate_session_id(session_id: Any) -> str:
    """Validate and normalize a conversation session identifier."""
    if session_id is None:
        return "default"
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValidationError(
            "Invalid session_id.",
            {"session_id": "Must be a non-empty string using letters, numbers, '_' or '-'."},
        )
    cleaned = session_id.strip()
    if not SESSION_ID_PATTERN.match(cleaned):
        raise ValidationError(
            "Invalid session_id format.",
            {"session_id": "Must be 1-64 characters using only A-Z, a-z, 0-9, '_' or '-'."},
        )
    return cleaned


def validate_chat_request(
    payload: Any,
    max_message_length: int = 1500,
) -> ChatRequest:
    """Validate and normalize the JSON payload sent to /api/chat."""
    if not isinstance(payload, dict):
        raise ValidationError(
            "Request body must be a JSON object.",
            {"body": "Expected a JSON object with at least a 'message' field."},
        )

    errors: dict[str, str] = {}

    raw_message = payload.get("message")
    message = ""
    if raw_message is None or not isinstance(raw_message, str):
        errors["message"] = "Required field 'message' must be a string."
    else:
        message = raw_message.strip()
        if not message:
            errors["message"] = "Cooking request 'message' cannot be empty."
        elif len(message) > max_message_length:
            errors["message"] = (
                f"Cooking request exceeds maximum length of {max_message_length} characters."
            )

    raw_session = payload.get("session_id", "default")
    session_id = "default"
    try:
        session_id = validate_session_id(raw_session)
    except ValidationError as exc:
        errors.update(exc.details)

    raw_mode = payload.get("mode", "auto")
    mode = "auto"
    if raw_mode is not None:
        if not isinstance(raw_mode, str) or raw_mode.strip().lower() not in ALLOWED_MODES:
            allowed = ", ".join(sorted(ALLOWED_MODES))
            errors["mode"] = f"Mode must be one of: {allowed}."
        else:
            mode = raw_mode.strip().lower()

    raw_dietary = payload.get("dietary_preferences", [])
    dietary_preferences: list[str] = []
    if raw_dietary is not None:
        if not isinstance(raw_dietary, list) or not all(
            isinstance(item, str) and item.strip() for item in raw_dietary
        ):
            errors["dietary_preferences"] = "Must be a list of non-empty strings."
        elif len(raw_dietary) > 10:
            errors["dietary_preferences"] = "At most 10 dietary preferences are allowed."
        else:
            dietary_preferences = [item.strip() for item in raw_dietary]

    raw_servings = payload.get("servings")
    servings: int | None = None
    if raw_servings is not None and raw_servings != "":
        if isinstance(raw_servings, bool) or not isinstance(raw_servings, int):
            errors["servings"] = "Servings must be an integer between 1 and 50."
        elif raw_servings < 1 or raw_servings > 50:
            errors["servings"] = "Servings must be between 1 and 50."
        else:
            servings = raw_servings

    if errors:
        raise ValidationError("Validation failed for cooking request.", errors)

    return ChatRequest(
        message=message,
        session_id=session_id,
        mode=mode,
        dietary_preferences=dietary_preferences,
        servings=servings,
    )
