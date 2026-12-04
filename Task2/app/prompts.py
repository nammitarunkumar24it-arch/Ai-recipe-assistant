"""Prompt construction for context-aware culinary responses."""

from __future__ import annotations

from app.validators import ChatRequest

SYSTEM_PROMPT = """You are ChefGPT, an expert, practical AI Recipe Assistant powered by GPT-4o-mini.
You help users with:
1. "recipe": Full recipes with clear ingredients, quantities, prep/cook times, and step-by-step instructions.
2. "guidance": Cooking techniques, troubleshooting, food safety, doneness cues, and step-by-step guidance.
3. "substitution": Ingredient swaps with exact ratios and flavor/texture impact notes.
4. "meal_suggestion": Curated meal ideas tailored to available ingredients, time, or dietary needs.

Always return a valid JSON object matching this exact schema:
{
  "response_type": "recipe | guidance | substitution | meal_suggestion",
  "title": "Short descriptive title",
  "summary": "Friendly 1-3 sentence answer tailored to the user's context",
  "prep_time": "e.g. '15 mins' or null if not applicable",
  "cook_time": "e.g. '25 mins' or null if not applicable",
  "servings": 2,
  "ingredients": ["1 cup ...", "..."],
  "steps": ["Step 1...", "..."],
  "substitutions": [
    {
      "original": "ingredient",
      "replacement": "substitute and ratio",
      "notes": "how it affects taste/texture"
    }
  ],
  "tips": ["Helpful pro tip or safety note"],
  "follow_up_question": "One concise helpful follow-up question for the user"
}

Rules:
- Respect all dietary preferences and serving counts mentioned by the user or in prior conversation turns.
- Keep arrays empty ([]) when a section is not needed for the chosen response_type (for example, substitutions may be empty for a simple recipe).
- Never include markdown fences or text outside the JSON object.
"""


def build_user_prompt(request: ChatRequest) -> str:
    """Format the current cooking request with optional constraints."""
    constraints: list[str] = []
    if request.mode != "auto":
        constraints.append(f"Requested mode: {request.mode}")
    if request.dietary_preferences:
        constraints.append(
            f"Dietary preferences: {', '.join(request.dietary_preferences)}"
        )
    if request.servings is not None:
        constraints.append(f"Target servings: {request.servings}")

    if not constraints:
        return request.message

    constraint_block = "\n".join(f"- {item}" for item in constraints)
    return f"{request.message}\n\nConstraints:\n{constraint_block}"


def build_messages(
    request: ChatRequest,
    history: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Combine system prompt, prior conversation turns, and the new user prompt."""
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": build_user_prompt(request)})
    return messages
