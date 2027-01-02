from pydantic import SecretStr
from test_chat import THREADS, ask, note
from test_chat import reader as reader  # noqa: PLC0414

from app.ai import provider, routing
from app.config import settings

RAW = '{"blocks":[{"label":"","evidence":[{"id":"S1.1"}],"answer":"42 seconds."}],"suggestions":[]}'


def test_consent_and_fallback(reader, monkeypatch):
    note(reader)
    calls = []

    def alternate(*args):
        calls.append("other")
        if calls.count("other") > 1:
            raise routing.Failure("rate")
        return RAW

    async def gemini(*args):
        calls.append("default")
        yield RAW

    monkeypatch.setattr(provider, "generate", gemini)
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("test"))
    monkeypatch.setattr(routing, "alternate", alternate)
    monkeypatch.setattr(routing.usage, "reserve", lambda *args: None)
    assert ask(reader)[-1]["generated_by"].startswith("Gemini")
    res = ask(reader, allow_groq=True)[-1]
    assert res["generated_by"].startswith("Groq")
    assert (
        reader.get(THREADS + "/" + res["thread"]["id"]).json()["messages"][-1][
            "generated_by"
        ]
        == res["generated_by"]
    )
    for _ in range(2):
        assert ask(reader, allow_groq=True)[-1]["generated_by"].startswith("Gemini")
    assert calls == ["default", "other", "other", "default", "default"]


def test_decomposition_and_scope(reader):
    from app.ai import dialogue

    assert not dialogue.decompose("How does attention work?")
    assert dialogue.decompose("Compare attention and retrieval") == [
        "attention",
        "retrieval",
    ]
    assert dialogue.continuation("Explain the latter")
    assert dialogue.rewrite(
        "Explain the latter", "Compare attention and retrieval", ""
    ).startswith("retrieval")
    doc = note(reader)
    note(reader, "The other clock ticks at midnight.")
    response = reader.post(
        "/api/v1/search",
        json={
            "document_ids": [doc],
            "question": "What ticks? How often does the beacon flash?",
        },
    )
    assert [r["document_id"] for r in response.json()] == [doc]


def test_neighbor_and_duplicates(reader):
    from sqlalchemy import select

    from app import retrieval
    from app.ai import embeddings
    from app.database import get_db
    from app.main import app
    from app.models import Chunk, Document

    doc = note(reader, "A long paragraph about the Atlas beacon. " * 45)
    from contextlib import contextmanager

    with contextmanager(app.dependency_overrides[get_db])() as db:
        chunks = db.scalars(
            select(Chunk).where(Chunk.document_id == doc).order_by(Chunk.position)
        ).all()
        first = chunks[0]
        chunks = [first] + [
            Chunk(
                document_id=first.document_id,
                position=i,
                content="...",
                embedding_model=first.embedding_model,
                embedding=first.embedding,
            )
            for i in (50, 51)
        ]
        first.position = 49
        db.add_all(chunks)
        second = chunks[1]
        first.content = "Beacon " * 100
        second.content = "The continuation with timing."
        chunks[2].content = first.content
        db.flush()
        scope = retrieval.candidates(
            db,
            db.get(Document, first.document_id).workspace_id,
            [first.document_id],
            [1] * embeddings.profile()[1],
        )
        assert retrieval.complete_context(db, scope, [first.id, chunks[2].id], 5) == [
            first.id,
            second.id,
        ]
