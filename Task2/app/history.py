"""Thread-safe in-memory conversation history store keyed by session ID."""

from __future__ import annotations

from collections import defaultdict
from threading import Lock


class ConversationStore:
    """Manages bounded multi-turn conversation history per user session."""

    def __init__(self, max_turns: int = 10) -> None:
        self._max_messages = max(1, max_turns) * 2
        self._sessions: dict[str, list[dict[str, str]]] = defaultdict(list)
        self._lock = Lock()

    def get_history(self, session_id: str) -> list[dict[str, str]]:
        """Return a shallow copy of stored messages for the given session."""
        with self._lock:
            return [dict(msg) for msg in self._sessions.get(session_id, [])]

    def append_turn(
        self,
        session_id: str,
        user_message: str,
        assistant_message: str,
    ) -> list[dict[str, str]]:
        """Append a user/assistant exchange and enforce the max turn window."""
        with self._lock:
            history = self._sessions[session_id]
            history.append({"role": "user", "content": user_message})
            history.append({"role": "assistant", "content": assistant_message})
            if len(history) > self._max_messages:
                self._sessions[session_id] = history[-self._max_messages :]
            return [dict(msg) for msg in self._sessions[session_id]]

    def clear_session(self, session_id: str) -> bool:
        """Delete stored history for a session. Returns True if it existed."""
        with self._lock:
            return self._sessions.pop(session_id, None) is not None
