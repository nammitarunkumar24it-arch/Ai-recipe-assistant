"""Automated tests covering normal, invalid, and edge-case requests."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2 as httpx
from openai import APIConnectionError, APITimeoutError, AuthenticationError, RateLimitError

from app import create_app
from app.config import Config
from app.llm_client import RecipeAssistantLLM


def _make_config(**overrides) -> Config:
    defaults = {
        "openai_api_key": "sk-test-1234567890",
        "openai_model": "gpt-4o-mini",
        "openai_timeout_seconds": 15,
        "flask_env": "testing",
        "flask_debug": False,
        "max_history_turns": 10,
        "max_message_length": 200,
        "use_mock_llm": False,
    }
    defaults.update(overrides)
    return Config(**defaults)


def _mock_openai_client(payload: dict) -> MagicMock:
    client = MagicMock()
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
    )
    client.chat.completions.create.return_value = completion
    return client


def _dummy_httpx_request() -> httpx.Request:
    return httpx.Request("POST", "https://api.openai.com/v1/chat/completions")


def _dummy_httpx_response(status_code: int) -> httpx.Response:
    return httpx.Response(status_code=status_code, request=_dummy_httpx_request())


def test_health_and_ui_routes():
    app = create_app(config=_make_config(openai_api_key=""))
    client = app.test_client()

    health_res = client.get("/health")
    assert health_res.status_code == 200
    health_data = health_res.get_json()
    assert health_data["status"] == "ok"
    assert health_data["model"] == "gpt-4o-mini"
    assert health_data["api_key_configured"] is False

    ui_res = client.get("/")
    assert ui_res.status_code == 200
    assert b"AI Recipe Assistant" in ui_res.data


def test_normal_recipe_request_and_context_history():
    expected_payload = {
        "response_type": "recipe",
        "title": "Garlic Butter Salmon",
        "summary": "A quick 20-minute weeknight salmon recipe.",
        "prep_time": "5 mins",
        "cook_time": "15 mins",
        "servings": 2,
        "ingredients": ["2 salmon fillets", "2 tbsp butter", "3 cloves garlic"],
        "steps": ["Pat salmon dry.", "Sear in garlic butter for 4 mins per side."],
        "substitutions": [],
        "tips": ["Serve with lemon wedges."],
        "follow_up_question": "Would you like a side dish suggestion?",
    }
    mock_openai = _mock_openai_client(expected_payload)
    cfg = _make_config()
    app = create_app(config=cfg, llm_client=RecipeAssistantLLM(cfg, client=mock_openai))
    client = app.test_client()

    res1 = client.post(
        "/api/chat",
        json={
            "session_id": "dinner_1",
            "message": "Give me a garlic butter salmon recipe",
            "mode": "recipe",
            "servings": 2,
            "dietary_preferences": ["gluten-free"],
        },
    )
    assert res1.status_code == 200
    body1 = res1.get_json()
    assert body1["status"] == "success"
    assert body1["context_turns"] == 1
    assert body1["data"]["response_type"] == "recipe"
    assert body1["data"]["title"] == "Garlic Butter Salmon"

    call_kwargs = mock_openai.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-4o-mini"
    assert call_kwargs["response_format"] == {"type": "json_object"}
    assert "gluten-free" in call_kwargs["messages"][-1]["content"]

    # Second turn should include prior conversation history
    sub_payload = {
        "response_type": "substitution",
        "title": "Dairy-Free Butter Swap",
        "summary": "Use olive oil or plant-based butter instead of dairy butter.",
        "prep_time": None,
        "cook_time": None,
        "servings": 2,
        "ingredients": [],
        "steps": [],
        "substitutions": [
            {
                "original": "2 tbsp butter",
                "replacement": "2 tbsp extra-virgin olive oil",
                "notes": "Keeps the sear crisp and dairy-free.",
            }
        ],
        "tips": [],
        "follow_up_question": "Need herb pairing ideas?",
    }
    mock_openai.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(sub_payload)))]
    )

    res2 = client.post(
        "/api/chat",
        json={"session_id": "dinner_1", "message": "Make it dairy-free please"},
    )
    assert res2.status_code == 200
    body2 = res2.get_json()
    assert body2["context_turns"] == 2
    assert body2["data"]["response_type"] == "substitution"

    second_messages = mock_openai.chat.completions.create.call_args.kwargs["messages"]
    assert any(
        msg["role"] == "user" and "garlic butter salmon" in msg["content"]
        for msg in second_messages
    )
    assert any(
        msg["role"] == "assistant" and "Garlic Butter Salmon" in msg["content"]
        for msg in second_messages
    )

    hist_res = client.get("/api/history/dinner_1")
    assert hist_res.status_code == 200
    assert hist_res.get_json()["turns"] == 2

    del_res = client.delete("/api/history/dinner_1")
    assert del_res.status_code == 200
    assert del_res.get_json()["cleared"] is True


def test_invalid_requests_return_400_json():
    app = create_app(config=_make_config(use_mock_llm=True))
    client = app.test_client()

    # Non-JSON payload
    res_non_json = client.post("/api/chat", data="not json", content_type="text/plain")
    assert res_non_json.status_code == 400
    assert res_non_json.get_json()["error"]["code"] == "invalid_json"

    # JSON array instead of object
    res_list = client.post("/api/chat", json=["hello"])
    assert res_list.status_code == 400
    assert res_list.get_json()["error"]["code"] == "validation_error"

    # Empty/whitespace message
    res_empty = client.post("/api/chat", json={"message": "   "})
    assert res_empty.status_code == 400
    assert "message" in res_empty.get_json()["error"]["details"]

    # Over-length message
    res_long = client.post("/api/chat", json={"message": "a" * 201})
    assert res_long.status_code == 400
    assert "message" in res_long.get_json()["error"]["details"]

    # Invalid mode, servings, dietary_preferences, and session_id
    res_bad_fields = client.post(
        "/api/chat",
        json={
            "message": "Pasta recipe",
            "mode": "unknown_mode",
            "servings": 0,
            "dietary_preferences": "vegan",
            "session_id": "bad session!",
        },
    )
    assert res_bad_fields.status_code == 400
    details = res_bad_fields.get_json()["error"]["details"]
    assert {"mode", "servings", "dietary_preferences", "session_id"} <= set(details)


def test_openai_error_handling_and_edge_cases():
    # Missing API key
    no_key_app = create_app(config=_make_config(openai_api_key=""))
    no_key_client = no_key_app.test_client()
    res_missing = no_key_client.post("/api/chat", json={"message": "Tomato soup"})
    assert res_missing.status_code == 503
    assert res_missing.get_json()["error"]["code"] == "missing_api_key"

    # Authentication error
    cfg = _make_config()
    mock_openai = MagicMock()
    mock_openai.chat.completions.create.side_effect = AuthenticationError(
        "bad key", response=_dummy_httpx_response(401), body=None
    )
    app = create_app(config=cfg, llm_client=RecipeAssistantLLM(cfg, client=mock_openai))
    client = app.test_client()
    res_auth = client.post("/api/chat", json={"message": "Tomato soup"})
    assert res_auth.status_code == 401
    assert res_auth.get_json()["error"]["code"] == "openai_auth_error"

    # Rate limit error
    mock_openai.chat.completions.create.side_effect = RateLimitError(
        "rate limit", response=_dummy_httpx_response(429), body=None
    )
    res_rate = client.post("/api/chat", json={"message": "Tomato soup"})
    assert res_rate.status_code == 429
    assert res_rate.get_json()["error"]["code"] == "openai_rate_limit"

    # Timeout error
    mock_openai.chat.completions.create.side_effect = APITimeoutError(
        request=_dummy_httpx_request()
    )
    res_timeout = client.post("/api/chat", json={"message": "Tomato soup"})
    assert res_timeout.status_code == 504
    assert res_timeout.get_json()["error"]["code"] == "openai_timeout"

    # Connection error
    mock_openai.chat.completions.create.side_effect = APIConnectionError(
        request=_dummy_httpx_request()
    )
    res_conn = client.post("/api/chat", json={"message": "Tomato soup"})
    assert res_conn.status_code == 503
    assert res_conn.get_json()["error"]["code"] == "openai_connection_error"

    # Malformed JSON from model
    mock_openai.chat.completions.create.side_effect = None
    mock_openai.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="not-valid-json"))]
    )
    res_bad_json = client.post("/api/chat", json={"message": "Tomato soup"})
    assert res_bad_json.status_code == 502
    assert res_bad_json.get_json()["error"]["code"] == "invalid_model_output"


def test_history_truncation_and_mock_mode():
    app = create_app(config=_make_config(max_history_turns=2, use_mock_llm=True))
    client = app.test_client()

    for idx in range(1, 4):
        res = client.post(
            "/api/chat",
            json={
                "session_id": "window_test",
                "message": f"Suggest dinner #{idx}",
                "mode": "meal_suggestion",
            },
        )
        assert res.status_code == 200
        assert res.get_json()["data"]["response_type"] == "meal_suggestion"

    hist = client.get("/api/history/window_test").get_json()
    assert hist["turns"] == 2
    assert "Suggest dinner #1" not in hist["messages"][0]["content"]
    assert "Suggest dinner #2" in hist["messages"][0]["content"]
