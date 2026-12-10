from collections import defaultdict
from datetime import UTC, datetime

from agent.domain.models import (
    Conversation,
    ConversationSummary,
    Message,
    ToolCall,
    TurnRecord,
    conversation_title,
)


class InMemoryConversationStore:
    """Implementa el puerto ConversationStore en memoria."""

    # ponytail: se pierde al reiniciar y no escala a varias réplicas; Cosmos DB en T4
    def __init__(self) -> None:
        self._sessions: defaultdict[str, list[Message]] = defaultdict(list)
        self._pending: dict[str, ToolCall] = {}
        self._turns: defaultdict[str, list[TurnRecord]] = defaultdict(list)
        self._updated: dict[str, datetime] = {}  # en orden de actualización: la última sesión tocada va al final

    def get(self, session_id: str) -> list[Message]:
        return list(self._sessions[session_id])

    def append(self, session_id: str, message: Message) -> None:
        self._sessions[session_id].append(message)

    def pending(self, session_id: str) -> ToolCall | None:
        return self._pending.get(session_id)

    def set_pending(self, session_id: str, call: ToolCall | None) -> None:
        if call is None:
            self._pending.pop(session_id, None)
        else:
            self._pending[session_id] = call

    def record(self, session_id: str, messages: list[Message], turn: TurnRecord, pending: ToolCall | None) -> None:
        self._sessions[session_id].extend(messages)
        self._turns[session_id].append(turn)
        if pending:
            self._pending[session_id] = pending
        self._updated.pop(session_id, None)
        self._updated[session_id] = datetime.now(UTC)

    def conversations(self, limit: int) -> list[ConversationSummary]:
        recent = list(reversed(self._updated))[:limit]
        return [
            ConversationSummary(
                session_id=session_id,
                title=conversation_title(self._turns[session_id]),
                updated_at=self._updated[session_id],
                turns=len(self._turns[session_id]),
                waiting=session_id in self._pending,
            )
            for session_id in recent
        ]

    def conversation(self, session_id: str) -> Conversation | None:
        if session_id not in self._updated:
            return None
        turns = list(self._turns[session_id])
        return Conversation(
            session_id=session_id,
            title=conversation_title(turns),
            created_at=turns[0].at if turns else None,
            updated_at=self._updated[session_id],
            turns=turns,
            pending_action=self._pending.get(session_id),
        )
