import logging
from time import perf_counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from azure.cosmos import ContainerProxy
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError

from agent.domain.errors import AgentError, ErrorKind
from agent.domain.models import (
    Conversation,
    ConversationSummary,
    Message,
    ToolCall,
    TurnRecord,
    conversation_title,
)

# shortcut: sin filtro por dueño; agregar owner = X-MS-CLIENT-PRINCIPAL-ID antes de usuarios reales
LIST_QUERY = (
    "SELECT TOP @limit c.id, c.title, c._ts, c.pending, ARRAY_LENGTH(c.turns) AS turns, "
    "ARRAY(SELECT VALUE m.content FROM m IN c.messages WHERE m.role = 'user') AS questions "
    "FROM c ORDER BY c._ts DESC"
)

log = logging.getLogger(__name__)
class CosmosConversationStore:
    """Implements ConversationStore on the team's Cosmos DB container.

    One document per session: {id, userId, messages, pending, title, turns}.
    The container is partitioned by /userId and the agent has no users,
    so the session id is also the partition.
    messages is the model's memory; turns is what the customer saw, for Supi. Sessions saved before turns existed
    have only messages: their turns are rebuilt from it.
    """

    def __init__(self, container: ContainerProxy) -> None:
        self.container = container

    def get(self, session_id: str) -> list[Message]:
        return self._read(session_id)["messages"]

    def append(self, session_id: str, message: Message) -> None:
        document = self._read(session_id)
        document["messages"].append(message)
        self._write(document)

    def pending(self, session_id: str) -> ToolCall | None:
        pending = self._read(session_id)["pending"]
        return ToolCall.model_validate(pending) if pending else None

    def set_pending(self, session_id: str, call: ToolCall | None) -> None:
        document = self._read(session_id)
        document["pending"] = call.model_dump() if call else None
        self._write(document)

    def record(self, session_id: str, messages: list[Message], turn: TurnRecord, pending: ToolCall | None) -> None:
        document = self._read(session_id)
        turns = document.get("turns")
        if turns is None:  # sesión anterior al historial: sus turnos salen de messages antes de agregar el nuevo
            turns = [old.model_dump(mode="json") for old in _turns_from(document["messages"], _updated_at(document))]
        document["messages"].extend(messages)
        document["turns"] = [*turns, turn.model_dump(mode="json")]
        document["title"] = document.get("title") or conversation_title(
            [TurnRecord.model_validate(saved) for saved in document["turns"]])
        if pending:
            document["pending"] = pending.model_dump()
        self._write(document)

    def conversations(self, limit: int) -> list[ConversationSummary]:
        with _cosmos_errors():
            rows = list(self.container.query_items(
                query=LIST_QUERY,
                parameters=[{"name": "@limit", "value": limit}],
                enable_cross_partition_query=True,
            ))
        return [
            ConversationSummary(
                session_id=row["id"],
                title=row.get("title") or (row["questions"][0][:80] if row["questions"] else "Conversación"),
                updated_at=_updated_at(row),
                turns=row.get("turns", len(row["questions"])),
                waiting=bool(row.get("pending")),
            )
            for row in rows
        ]

    def conversation(self, session_id: str) -> Conversation | None:
        with _cosmos_errors():
            try:
                document = self.container.read_item(item=session_id, partition_key=session_id)
            except CosmosResourceNotFoundError:
                return None
        updated_at = _updated_at(document)
        if "turns" in document:
            turns = [TurnRecord.model_validate(saved) for saved in document["turns"]]
        else:
            turns = _turns_from(document["messages"], updated_at)
        pending = document.get("pending")
        return Conversation(
            session_id=session_id,
            title=document.get("title") or conversation_title(turns),
            created_at=turns[0].at if turns else None,
            updated_at=updated_at,
            turns=turns,
            pending_action=ToolCall.model_validate(pending) if pending else None,
        )

    def _read(self, session_id: str) -> dict[str, Any]:
        started = perf_counter()
        try:
            document = self.container.read_item(item=session_id, partition_key=session_id)
        except CosmosResourceNotFoundError:
            log.info(
                "Cosmos DB lectura: sesión=%s encontrado=no duración_ms=%.1f",
                session_id,
                (perf_counter() - started) * 1000,
            )
            return {"id": session_id, "userId": session_id, "messages": [], "pending": None}
        except CosmosHttpResponseError as error:
            log.warning("Cosmos DB lectura fallida: sesión=%s HTTP=%s", session_id, error.status_code)
            raise AgentError(ErrorKind.UPSTREAM, f"error de Cosmos DB: HTTP {error.status_code}") from error
        log.info(
            "Cosmos DB lectura: sesión=%s encontrado=sí duración_ms=%.1f",
            session_id,
            (perf_counter() - started) * 1000,
        )
        return document
    
    def _write(self, document: dict[str, Any]) -> None:
        session_id = document["id"]
        started = perf_counter()
        try:
            self.container.upsert_item(body=document)
        except CosmosHttpResponseError as error:
            log.warning("Cosmos DB escritura fallida: sesión=%s HTTP=%s", session_id, error.status_code)
            raise AgentError(ErrorKind.UPSTREAM, f"error de Cosmos DB: HTTP {error.status_code}") from error
        log.info(
            "Cosmos DB escritura: sesión=%s duración_ms=%.1f",
            session_id,
            (perf_counter() - started) * 1000,
        )


def _updated_at(document: dict[str, Any]) -> datetime:
    """_ts lo pone Cosmos en cada escritura (segundos); un documento nuevo todavía no lo tiene."""
    return datetime.fromtimestamp(document["_ts"], UTC) if "_ts" in document else datetime.now(UTC)


def _turns_from(messages: list[Message], at: datetime) -> list[TurnRecord]:
    """Los turnos de una sesión antigua, desde la memoria del modelo: cada user abre un turno y el assistant que sigue
    es su respuesta; un assistant sin user es la decisión del asesor. Los system (datos de tools) no se muestran."""
    turns: list[TurnRecord] = []
    question: str | None = None
    for message in messages:
        if message["role"] == "user":
            if question is not None:  # una pregunta sin respuesta guardada
                turns.append(TurnRecord(at=at, question=question, answer=""))
            question = message["content"]
        elif message["role"] == "assistant":
            turns.append(TurnRecord(at=at, question=question, answer=message["content"]))
            question = None
    if question is not None:
        turns.append(TurnRecord(at=at, question=question, answer=""))
    return turns


@contextmanager
def _cosmos_errors() -> Iterator[None]:
    try:
        yield
    except CosmosHttpResponseError as error:
        raise AgentError(
            ErrorKind.UPSTREAM,
            f"error de Cosmos DB: HTTP {error.status_code}",
        ) from error
