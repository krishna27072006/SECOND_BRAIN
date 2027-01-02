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


def test_quality_rules():
    from app.ai import quality

    evidence = ["The fee is 12 credits. A student with ID pays nothing."]
    named = "A decoder like Nova relies on a causal mask."
    assert (
        quality.scope_claims(
            named, ["Nova completes text.", "A causal mask blocks future tokens."]
        )
        != named
    )
    assert quality.scope_claims(named, [named]) == named
    assert not quality.supported("The fee is 99 credits.", evidence)
    assert quality.supported("A student with ID pays 0 credits.", evidence)
    assert not quality.supported("Accuracy was 92%.", ["The score was 78%."])
    assert quality.missing(
        {"Hindi", "example", "mechanism", "comparison"}, "Too short."
    ) == ["Hindi", "comparison", "example", "mechanism"]
    assert not quality.missing({"Hindi", "example"}, "उदाहरण के लिए")
    assert not quality.missing(
        {"English", "comparison"}, "While both work, each differs."
    )
    assert "2 bullets" not in quality.requirements(
        {
            "question": "Use one paragraph",
            "depth": "standard",
            "personal_context": [
                {"category": "Preference", "value": "Exactly two bullets."}
            ],
        }
    )


def test_bounded_revision(reader, monkeypatch):
    note(reader)
    calls = []

    async def generate(*args):
        calls.append(1)
        yield (
            RAW
            if len(calls) == 1
            else RAW.replace("42 seconds.", "For example, wait 42 seconds.")
        )

    monkeypatch.setattr(provider, "generate", generate)
    events = ask(reader, question="Give an example of the beacon interval.")
    assert len(calls) == 2
    assert "For example" in events[-2]["text"]
    assert sum(e["type"] == "delta" for e in events) == 1


def test_no_memory_transfer(reader, monkeypatch):
    note(reader)
    assert reader.post(
        "/api/v1/memories",
        json={"category": "Preference", "content": "Use exactly two bullets."},
    ).is_success
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("test"))

    def forbidden(*args):
        raise AssertionError

    monkeypatch.setattr(routing, "alternate", forbidden)

    async def generate(*args):
        yield RAW.replace(
            '}],"suggestions"',
            '},{"label":"Detail","evidence":[{"id":"S1.1"}],"answer":"The beacon flashes."}],"suggestions"',
        )

    monkeypatch.setattr(provider, "generate", generate)
    events = ask(reader, allow_groq=True)
    assert events[-1]["generated_by"].startswith("Gemini")
    assert events[-2]["text"].count("- ") == 2


def test_cited_abstention(reader, monkeypatch):
    note(reader)

    async def generate(*args):
        yield RAW.replace(
            "42 seconds.",
            "The provided documents do not state the salary of the coordinator.",
        )

    monkeypatch.setattr(provider, "generate", generate)
    events = ask(reader, question="What is the salary?")
    assert not events[-1]["sources"]
    assert len([e for e in events if e["type"] == "delta"]) == 1
    assert "enough evidence" in events[-2]["text"]
