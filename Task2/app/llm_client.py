"""OpenAI GPT-4o-mini client wrapper with structured error handling."""

from __future__ import annotations

import json
from typing import Any

from openai import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    RateLimitError,
)

from app.config import Config
from app.validators import ChatRequest

VALID_RESPONSE_TYPES = frozenset(
    {"recipe", "guidance", "substitution", "meal_suggestion"}
)


class LLMClientError(Exception):
    """Represents a handled upstream LLM failure suitable for JSON API errors."""

    def __init__(
        self,
        message: str,
        error_code: str = "llm_error",
        status_code: int = 502,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code


def normalize_assistant_payload(
    raw_content: str,
    fallback_mode: str = "auto",
) -> dict[str, Any]:
    """Parse and normalize the JSON response from GPT-4o-mini into a stable schema."""
    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        raise LLMClientError(
            "Received malformed JSON from the AI model.",
            error_code="invalid_model_output",
            status_code=502,
        ) from exc

    if not isinstance(parsed, dict):
        raise LLMClientError(
            "AI model returned an unexpected payload structure.",
            error_code="invalid_model_output",
            status_code=502,
        )

    default_type = fallback_mode if fallback_mode in VALID_RESPONSE_TYPES else "recipe"
    response_type = str(parsed.get("response_type", default_type)).strip().lower()
    if response_type not in VALID_RESPONSE_TYPES:
        response_type = default_type

    return {
        "response_type": response_type,
        "title": str(parsed.get("title") or "Culinary Suggestion"),
        "summary": str(parsed.get("summary") or ""),
        "prep_time": parsed.get("prep_time"),
        "cook_time": parsed.get("cook_time"),
        "servings": parsed.get("servings"),
        "ingredients": _ensure_str_list(parsed.get("ingredients")),
        "steps": _ensure_str_list(parsed.get("steps")),
        "substitutions": _ensure_substitutions(parsed.get("substitutions")),
        "tips": _ensure_str_list(parsed.get("tips")),
        "follow_up_question": parsed.get("follow_up_question") or "",
    }


def _ensure_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item is not None and str(item).strip()]


def _ensure_substitutions(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    cleaned: list[dict[str, str]] = []
    for item in value:
        if isinstance(item, dict):
            cleaned.append(
                {
                    "original": str(item.get("original", "")),
                    "replacement": str(item.get("replacement", "")),
                    "notes": str(item.get("notes", "")),
                }
            )
    return cleaned


class RecipeAssistantLLM:
    """Service responsible for calling OpenAI GPT-4o-mini or explicit mock mode."""

    def __init__(self, config: Config, client: OpenAI | None = None) -> None:
        self._config = config
        self._client = client

    def _get_client(self) -> OpenAI:
        if self._client is not None:
            return self._client
        if not self._config.is_api_key_configured:
            raise LLMClientError(
                "OPENAI_API_KEY is not configured. Add a valid key to your .env file.",
                error_code="missing_api_key",
                status_code=503,
            )
        self._client = OpenAI(
            api_key=self._config.openai_api_key,
            timeout=self._config.openai_timeout_seconds,
        )
        return self._client

    def generate(
        self,
        messages: list[dict[str, str]],
        request: ChatRequest,
    ) -> dict[str, Any]:
        """Send prompt and conversation history to GPT-4o-mini and parse JSON output."""
        if self._config.use_mock_llm:
            return self._mock_response(request)

        client = self._get_client()
        try:
            completion = client.chat.completions.create(
                model=self._config.openai_model,
                messages=messages,
                temperature=0.5,
                response_format={"type": "json_object"},
            )
        except AuthenticationError as exc:
            raise LLMClientError(
                "OpenAI authentication failed. Check your OPENAI_API_KEY.",
                error_code="openai_auth_error",
                status_code=401,
            ) from exc
        except RateLimitError as exc:
            raise LLMClientError(
                "OpenAI rate limit or quota exceeded. Please try again shortly.",
                error_code="openai_rate_limit",
                status_code=429,
            ) from exc
        except APITimeoutError as exc:
            raise LLMClientError(
                "OpenAI request timed out. Please retry your cooking request.",
                error_code="openai_timeout",
                status_code=504,
            ) from exc
        except APIConnectionError as exc:
            raise LLMClientError(
                "Unable to reach the OpenAI API. Check network connectivity.",
                error_code="openai_connection_error",
                status_code=503,
            ) from exc
        except APIError as exc:
            raise LLMClientError(
                f"OpenAI API returned an error: {exc}",
                error_code="openai_api_error",
                status_code=502,
            ) from exc
        except Exception as exc:
            raise LLMClientError(
                "Unexpected error while calling the AI recipe service.",
                error_code="unexpected_llm_error",
                status_code=500,
            ) from exc

        choices = getattr(completion, "choices", None) or []
        if not choices or not getattr(choices[0], "message", None):
            raise LLMClientError(
                "OpenAI returned an empty completion.",
                error_code="empty_model_output",
                status_code=502,
            )

        raw_content = choices[0].message.content or ""
        return normalize_assistant_payload(raw_content, fallback_mode=request.mode)

    @staticmethod
    def _mock_response(request: ChatRequest) -> dict[str, Any]:
        """Deterministic offline prototype response when USE_MOCK_LLM=true."""
        lower = request.message.lower()
        servings = request.servings or 2
        diet_note = (
            f" Tailored for {', '.join(request.dietary_preferences)}."
            if request.dietary_preferences
            else ""
        )

        if request.mode == "substitution" or "substitute" in lower or "instead of" in lower:
            return {
                "response_type": "substitution",
                "title": "Smart Ingredient Substitutions",
                "summary": f"Here are reliable pantry swaps for your request: '{request.message}'.{diet_note}",
                "prep_time": None,
                "cook_time": None,
                "servings": servings,
                "ingredients": [],
                "steps": [
                    "Measure the substitute at the recommended ratio before mixing.",
                    "Taste and adjust seasoning or acidity at the end of cooking.",
                ],
                "substitutions": [
                    {
                        "original": "Buttermilk (1 cup)",
                        "replacement": "1 cup milk + 1 tbsp lemon juice or white vinegar",
                        "notes": "Let rest 5 minutes to thicken; keeps baked goods tender.",
                    },
                    {
                        "original": "Heavy cream (1 cup)",
                        "replacement": "3/4 cup whole milk + 1/4 cup melted unsalted butter",
                        "notes": "Works well in sauces and soups; does not whip.",
                    },
                ],
                "tips": ["Add acid-based swaps gradually so delicate sauces do not split."],
                "follow_up_question": "Which dish are you making so I can fine-tune the ratio?",
            }

        if request.mode == "guidance" or "how do i" in lower or "temp" in lower:
            return {
                "response_type": "guidance",
                "title": "Step-by-Step Culinary Guidance",
                "summary": f"Practical technique guidance for: '{request.message}'.{diet_note}",
                "prep_time": "5 mins",
                "cook_time": "10 mins",
                "servings": servings,
                "ingredients": [],
                "steps": [
                    "Preheat your pan over medium heat until a drop of water sizzles.",
                    "Pat ingredients dry before searing to encourage browning instead of steaming.",
                    "Rest cooked proteins 5 minutes before slicing to retain juices.",
                ],
                "substitutions": [],
                "tips": ["Use an instant-read thermometer for consistent doneness."],
                "follow_up_question": "Would you like exact internal temperature targets?",
            }

        if request.mode == "meal_suggestion" or "suggest" in lower or "dinner" in lower:
            return {
                "response_type": "meal_suggestion",
                "title": "Quick Weeknight Meal Suggestions",
                "summary": f"Balanced meal ideas inspired by '{request.message}' for {servings} servings.{diet_note}",
                "prep_time": "10 mins",
                "cook_time": "20 mins",
                "servings": servings,
                "ingredients": [
                    "1 tbsp olive oil",
                    "2 cloves garlic, minced",
                    "Seasonal vegetables, chopped",
                    "Preferred protein or legumes",
                ],
                "steps": [
                    "Option 1: Garlic Herb Skillet Bowl with roasted greens and grains.",
                    "Option 2: 20-Minute Ginger Soy Stir-Fry over steamed jasmine rice.",
                    "Option 3: One-Pan Lemon Pepper Sheet-Pan Dinner.",
                ],
                "substitutions": [],
                "tips": ["Prep aromatics first so high-heat cooking stays stress-free."],
                "follow_up_question": "Which of these options would you like the full recipe for?",
            }

        return {
            "response_type": "recipe",
            "title": "Roasted Garlic & Herb Skillet Pasta",
            "summary": f"A quick, adaptable recipe based on '{request.message}' scaled for {servings} servings.{diet_note}",
            "prep_time": "10 mins",
            "cook_time": "15 mins",
            "servings": servings,
            "ingredients": [
                f"{servings * 100}g pasta of choice",
                "2 tbsp olive oil",
                "3 cloves garlic, thinly sliced",
                "1/2 tsp chili flakes",
                "1 cup baby spinach",
                "Salt, black pepper, and fresh parsley to taste",
            ],
            "steps": [
                "Boil pasta in salted water until al dente; reserve 1/2 cup pasta water.",
                "Warm olive oil over medium-low heat and gently sauté garlic and chili flakes until fragrant.",
                "Toss drained pasta with garlic oil, spinach, and splashes of pasta water until glossy.",
                "Season with salt, black pepper, and fresh herbs, then serve immediately.",
            ],
            "substitutions": [
                {
                    "original": "Baby spinach",
                    "replacement": "Kale or arugula (same volume)",
                    "notes": "Kale needs 2 extra minutes to wilt; arugula wilts instantly off heat.",
                }
            ],
            "tips": ["Do not brown the garlic too darkly or it turns bitter."],
            "follow_up_question": "Would you like a protein pairing or gluten-free adaptation?",
        }
