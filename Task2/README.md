# AI Recipe Assistant Prototype

A modular **Flask REST + OpenAI `gpt-4o-mini`** prototype implementing an interactive culinary assistant with request validation, multi-turn conversation history, structured JSON responses, resilient API error handling, and automated tests.

## Architecture Overview

```
Client (Web UI / REST)
   │
   ▼  POST /api/chat
[app/routes.py] ──► [app/validators.py] ──(Invalid)──► 400 JSON Validation Error
   │ (Valid)
   ▼
[app/history.py] + [app/prompts.py]  (Builds system prompt + bounded session history)
   │
   ▼
[app/llm_client.py] ──► OpenAI GPT-4o-mini (JSON mode)
   │                        │ (Exception / Timeout / Auth / RateLimit)
   │                        └──► 4xx/5xx JSON Error Response
   ▼ (Success)
Normalize context-aware JSON (recipe | guidance | substitution | meal_suggestion)
   │
   ▼
Update session history & return 200 JSON to Client UI
```

### Project Layout

- `run.py` — Development server entry point.
- `app/__init__.py` — Flask application factory (`create_app`).
- `app/config.py` — Secure environment configuration via `python-dotenv`.
- `app/validators.py` — Schema and boundary validation (`message`, `session_id`, `mode`, `dietary_preferences`, `servings`).
- `app/history.py` — Thread-safe, bounded per-session conversation history store.
- `app/prompts.py` — Culinary system prompt and context-aware user prompt builder.
- `app/llm_client.py` — OpenAI `gpt-4o-mini` integration, JSON normalization, and exception mapping.
- `app/routes.py` — Flask REST API (`/health`, `/api/chat`, `/api/history/<session_id>`) and UI route (`/`).
- `templates/index.html`, `static/style.css`, `static/app.js` — Interactive browser prototype with live REST JSON Inspector.
- `tests/test_app.py` — Unit and integration tests covering normal, invalid, and edge-case flows.

## Setup & Secure API Key Configuration

1. **Create and activate a virtual environment** (already created in `.venv` if running locally here):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure environment variables securely**:
   Copy `.env.example` to `.env` and add your OpenAI API key (never commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env`:
   ```env
   OPENAI_API_KEY=sk-...your-real-key...
   OPENAI_MODEL=gpt-4o-mini
   USE_MOCK_LLM=false
   ```
   > **Offline Preview Option:** If you want to explore the UI and REST JSON flow without an OpenAI key, set `USE_MOCK_LLM=true` in `.env`.

3. **Run the Flask prototype**:
   ```powershell
   .\.venv\Scripts\python.exe run.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

## REST API Usage

### `GET /health`
Returns server readiness and configuration status without exposing secrets.

### `POST /api/chat`
```json
{
  "session_id": "dinner_1",
  "message": "What can I substitute for buttermilk in pancakes?",
  "mode": "substitution",
  "servings": 4,
  "dietary_preferences": ["vegetarian"]
}
```
Returns `200 OK` with:
- `status`: `"success"`
- `session_id`: session identifier
- `context_turns`: stored turns in session history
- `data`: structured culinary object (`response_type`, `title`, `summary`, `prep_time`, `cook_time`, `servings`, `ingredients`, `steps`, `substitutions`, `tips`, `follow_up_question`)

Returns `400 Bad Request` on invalid payloads or `401`/`429`/`502`/`503`/`504` JSON error responses if the OpenAI API call fails.

### `GET /api/history/<session_id>` and `DELETE /api/history/<session_id>`
Inspect or clear stored conversation history for a session.

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Key Design Decisions

- **Application Factory (`create_app`)**: Decouples Flask routing from configuration and the LLM client, enabling dependency injection in tests without mutating global state.
- **Structured JSON Mode (`response_format={"type": "json_object"}`) + Normalization**: Guarantees the UI and REST clients always receive predictable fields regardless of whether the query is a recipe, cooking guidance, substitution, or meal suggestion.
- **Bounded Thread-Safe History**: Prevents unbounded token growth by keeping the most recent `MAX_HISTORY_TURNS` exchanges per `session_id`.
- **Explicit Error Taxonomy**: Separates client validation errors (`400`) from upstream OpenAI errors (`401`, `429`, `502`, `503`, `504`) so the frontend and API consumers can react accurately.
