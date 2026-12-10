import copy
import logging

import pytest
from azure.cosmos.exceptions import CosmosHttpResponseError

from fakes import FakeCosmosContainer as FakeContainer

from agent.domain.errors import AgentError, ErrorKind
from agent.domain.models import ToolCall
from agent.infrastructure.persistence.cosmos_store import CosmosConversationStore


class BrokenContainer:
    def read_item(self, item: str, partition_key: str) -> dict:
        raise CosmosHttpResponseError(status_code=403, message="forbidden")


def store(container=None) -> CosmosConversationStore:
    return CosmosConversationStore(container or FakeContainer())


def test_new_session_has_no_history_and_no_pending_action():
    s = store()
    assert s.get("s1") == []
    assert s.pending("s1") is None


def test_append_keeps_order_and_isolates_sessions():
    container = FakeContainer()
    s = store(container)
    s.append("s1", {"role": "user", "content": "hola"})
    s.append("s1", {"role": "assistant", "content": "qué tal"})
    s.append("s2", {"role": "user", "content": "otra"})

    assert s.get("s1") == [
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "qué tal"},
    ]
    assert s.get("s2") == [{"role": "user", "content": "otra"}]
    # the container partition is /userId: the agent has no users, the session is the partition
    assert container.items[("s1", "s1")]["userId"] == "s1"


def test_history_survives_a_new_store_on_the_same_container():
    container = FakeContainer()
    store(container).append("s1", {"role": "user", "content": "hola"})
    store(container).set_pending(
        "s1",
        ToolCall(id="c1", name="block_card", arguments={"card": "1234"}),
    )

    other_replica = store(container)
    assert other_replica.get("s1") == [{"role": "user", "content": "hola"}]
    assert other_replica.pending("s1") == ToolCall(
        id="c1", name="block_card", arguments={"card": "1234"}
    )


def test_clearing_the_pending_action_keeps_the_history():
    s = store()
    s.append("s1", {"role": "user", "content": "bloquea"})
    s.set_pending("s1", ToolCall(id="c1", name="block_card", arguments={}))
    s.set_pending("s1", None)

    assert s.pending("s1") is None
    assert s.get("s1") == [{"role": "user", "content": "bloquea"}]

def test_cosmos_logs_operation_and_duration_without_conversation_content(caplog):
    caplog.set_level(logging.INFO, logger="agent.infrastructure.persistence.cosmos_store")
    conversation_text = "mensaje privado de prueba"

    s = store()
    s.append("s1", {"role": "user", "content": conversation_text})
    s.get("s1")

    assert "Cosmos DB lectura: sesión=s1 encontrado=no duración_ms=" in caplog.text
    assert "Cosmos DB escritura: sesión=s1 duración_ms=" in caplog.text
    assert "Cosmos DB lectura: sesión=s1 encontrado=sí duración_ms=" in caplog.text
    assert all(record.levelno == logging.INFO for record in caplog.records)
    assert conversation_text not in caplog.text

def test_cosmos_failure_becomes_an_upstream_agent_error():
    with pytest.raises(AgentError) as error:
        store(BrokenContainer()).get("s1")
    assert error.value.kind is ErrorKind.UPSTREAM


def test_without_cosmos_endpoint_the_store_is_in_memory():
    from agent.infrastructure.bootstrap import build_store
    from agent.infrastructure.config.settings import CosmosSettings
    from agent.infrastructure.persistence.in_memory_store import InMemoryConversationStore

    assert isinstance(
        build_store(CosmosSettings(_env_file=None, endpoint="")),
        InMemoryConversationStore,
    )


def test_cosmos_endpoint_without_database_or_container_does_not_start():
    from agent.infrastructure.bootstrap import build_store
    from agent.infrastructure.config.settings import CosmosSettings

    settings = CosmosSettings(
        _env_file=None,
        endpoint="https://x.documents.azure.com:443/",
        database="workshop",
        container="",
    )
    with pytest.raises(
        RuntimeError,
        match="COSMOS_ENDPOINT requiere COSMOS_DATABASE y COSMOS_CONTAINER",
    ):
        build_store(settings)


LEGACY = {
    "id": "old", "userId": "old", "pending": None, "_ts": 1_765_000_000,
    "messages": [
        {"role": "user", "content": "Hola"},
        {"role": "assistant", "content": "Qué tal"},
        {"role": "system", "content": "Datos que devolvieron las tools en ese turno: ..."},
        {"role": "assistant", "content": "Listo, el asesor lo aprobó"},  # turno de la decisión del asesor
    ],
}


def legacy_container() -> FakeContainer:
    container = FakeContainer()
    container.items[("old", "old")] = copy.deepcopy(LEGACY)  # record modifica messages: cada test usa su copia
    return container


def test_a_legacy_session_is_rebuilt_from_messages():
    from datetime import UTC, datetime

    conversation = store(legacy_container()).conversation("old")

    assert [(turn.question, turn.answer) for turn in conversation.turns] == [
        ("Hola", "Qué tal"),
        (None, "Listo, el asesor lo aprobó"),
    ]
    assert conversation.title == "Hola"
    assert conversation.turns[0].intent is None
    assert conversation.updated_at == datetime.fromtimestamp(1_765_000_000, UTC)


def test_a_legacy_session_that_gets_a_new_turn_keeps_its_old_turns():
    from datetime import UTC, datetime

    from agent.domain.models import TurnRecord

    s = store(legacy_container())
    new = TurnRecord(at=datetime(2026, 12, 9, tzinfo=UTC), question="¿Y ahora?", answer="Nada más")
    s.record("old", [{"role": "user", "content": "¿Y ahora?"}, {"role": "assistant", "content": "Nada más"}], new, None)

    conversation = s.conversation("old")
    assert [turn.question for turn in conversation.turns] == ["Hola", None, "¿Y ahora?"]
    assert conversation.title == "Hola"
    assert s.get("old")[-1] == {"role": "assistant", "content": "Nada más"}


def test_legacy_sessions_appear_in_the_list_with_their_first_question():
    [summary] = store(legacy_container()).conversations(10)

    assert (summary.session_id, summary.title, summary.turns, summary.waiting) == ("old", "Hola", 1, False)
