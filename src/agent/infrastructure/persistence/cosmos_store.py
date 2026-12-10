import logging
from time import perf_counter
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from azure.cosmos import ContainerProxy
from azure.cosmos.exceptions import CosmosHttpResponseError, CosmosResourceNotFoundError

from agent.domain.errors import AgentError, ErrorKind
from agent.domain.models import Message, ToolCall

log = logging.getLogger(__name__)
class CosmosConversationStore:
    """Implements ConversationStore on the team's Cosmos DB container.

    One document per session: {id, userId, messages, pending}.
    The container is partitioned by /userId and the agent has no users,
    so the session id is also the partition.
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


@contextmanager
def _cosmos_errors() -> Iterator[None]:
    try:
        yield
    except CosmosHttpResponseError as error:
        raise AgentError(
            ErrorKind.UPSTREAM,
            f"error de Cosmos DB: HTTP {error.status_code}",
        ) from error
