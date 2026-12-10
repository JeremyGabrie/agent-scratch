"""El contrato del historial que ve Supi, igual en memoria y en Cosmos."""

from datetime import UTC, datetime

import pytest
from fakes import FakeCosmosContainer

from agent.domain.models import Intent, ToolCall, TurnRecord
from agent.infrastructure.persistence.cosmos_store import CosmosConversationStore
from agent.infrastructure.persistence.in_memory_store import InMemoryConversationStore

USER = {"role": "user", "content": "¿Plazo?"}
ASSISTANT = {"role": "assistant", "content": "15 días"}
REFUND = ToolCall(id="call-2", name="request_fee_refund", arguments={"fee_id": "FEE-4002"})


def turn(question: str | None = "¿Plazo?", answer: str = "15 días") -> TurnRecord:
    return TurnRecord(at=datetime(2026, 12, 9, 22, 0, tzinfo=UTC), question=question, answer=answer,
                      intent=Intent.PRODUCT_QUESTION)


@pytest.fixture(params=["memory", "cosmos"])
def store(request):
    return InMemoryConversationStore() if request.param == "memory" else CosmosConversationStore(FakeCosmosContainer())


def test_record_appends_messages_and_the_turn_in_one_write(store):
    store.record("s1", [USER, ASSISTANT], turn(), None)

    assert store.get("s1") == [USER, ASSISTANT]
    conversation = store.conversation("s1")
    assert conversation.turns == [turn()]
    assert conversation.title == "¿Plazo?"
    assert conversation.session_id == "s1"
    assert conversation.created_at == turn().at


def test_title_is_the_first_question_cut_to_80_characters(store):
    store.record("s1", [], turn(question="a" * 100), None)
    store.record("s1", [], turn(question="segunda"), None)

    assert store.conversation("s1").title == "a" * 80


def test_record_with_pending_sets_it_and_none_keeps_it(store):
    store.record("s1", [USER, ASSISTANT], turn(), REFUND)
    assert store.pending("s1") == REFUND

    store.record("s1", [USER, ASSISTANT], turn(), None)
    assert store.pending("s1") == REFUND
    assert store.conversation("s1").pending_action == REFUND


def test_conversations_are_newest_first_and_limited(store):
    for session in ("s1", "s2", "s3"):
        store.record(session, [USER, ASSISTANT], turn(), None)

    assert [summary.session_id for summary in store.conversations(2)] == ["s3", "s2"]


def test_a_session_moves_to_the_top_when_it_gets_a_new_turn(store):
    for session in ("s1", "s2"):
        store.record(session, [USER, ASSISTANT], turn(), None)
    store.record("s1", [USER, ASSISTANT], turn(), None)

    assert [summary.session_id for summary in store.conversations(10)] == ["s1", "s2"]


def test_summary_counts_turns_and_flags_a_waiting_action(store):
    store.record("s1", [USER, ASSISTANT], turn(), None)
    store.record("s1", [USER, ASSISTANT], turn(), REFUND)

    [summary] = store.conversations(10)
    assert summary.title == "¿Plazo?"
    assert summary.turns == 2
    assert summary.waiting is True


def test_unknown_session_has_no_conversation(store):
    assert store.conversation("nope") is None
