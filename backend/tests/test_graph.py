from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.graph.extract import Extraction, definitions, passages, validate

TEXT = "Machine Learning (ML) uses labeled data."
DATA = {
    "entities": [{"name": "ML", "kind": "concept", "passage": 1}],
    "relationships": [
        {
            "source": {"name": "Machine Learning", "kind": "concept"},
            "target": {"name": "labeled data", "kind": "topic"},
            "kind": "USES",
            "predicate": "uses",
            "passage": 1,
        }
    ],
}


def test_strict_graph():
    spans = passages(
        [SimpleNamespace(id=1, content=TEXT, cue_times=[[0, 12.8, 3]], seconds=0)]
    )
    assert spans[1] == (1, TEXT, 12)
    assert definitions("Large Language Model (LLM)")["LLM"] == "Large Language Model"
    assert not definitions("Machine Learning (ML) Maximum Likelihood (ML)")
    result = Extraction.model_validate(DATA)
    nodes, links = validate(result, spans)
    assert not validate(
        Extraction.model_validate(
            {**DATA, "relationships": [{**DATA["relationships"][0], "kind": "CAUSES"}]}
        ),
        spans,
    )[1]
    assert len(nodes) == 2 and len(links) == 1
    for text in (
        "Machine Learning and labeled data.",
        "Machine Learning never uses labeled data.",
        "Something else uses labeled data.",
    ):
        assert not validate(result, {1: (1, text, None)})[1]
    assert not validate(result, {2: (1, TEXT, None)})[0]
    with pytest.raises(ValidationError):
        Extraction.model_validate({**DATA, "untrusted": 1})
    with pytest.raises(ValidationError):
        Extraction.model_validate(
            {
                "relationships": [{**DATA["relationships"][0], "kind": "MADE_UP"}],
                "entities": [],
            }
        )


G = "/api/v1/graph"
D = "/api/v1/documents"


def setup_graph(client, monkeypatch):
    from test_library import fake, register

    from app.ai import embeddings

    register(client)
    monkeypatch.setattr(embeddings, "embed", fake)
    return [
        client.post(
            D + "/notes", json={"title": title, "body": TEXT + " " + title}
        ).json()["id"]
        for title in ("First note", "Second note")
    ]


def test_graph_lifecycle(client, monkeypatch):
    from test_library import register

    from app.graph import jobs

    assert client.get(G).status_code == 401
    a, b = setup_graph(client, monkeypatch)
    assert client.get(G + "?limit=51").status_code == 422
    assert client.post(G + "/generate").json()["queued"] == 2
    assert client.post(G + "/generate").json()["queued"] == 0
    assert jobs.claim()
    jobs.recover()

    def run():
        token, spans = jobs.claim()
        jobs.publish(token, spans, validate(Extraction.model_validate(DATA), spans))

    run()
    run()
    assert not jobs.claim()
    assert client.get(G + "/status").json()["counts"] == {"ready": 2}
    result = client.get(G + "?relation=USES").json()
    assert len(result["nodes"]) == 2 and len(result["edges"]) == 1
    assert client.get(G + "?relation=IS_A").json()["nodes"] == []
    ident = client.get(G + "?q=ml&kind=concept").json()["nodes"][0]["id"]
    entity = G + "/entities/" + ident
    edge = G + "/relationships/" + result["edges"][0]["id"]
    assert len(client.get(entity + "/connections").json()["nodes"]) == 2
    assert len(client.get(edge).json()["evidence"]) == 2
    assert client.get(entity).json()["aliases"] == ["ML"]
    assert client.get(edge + "?resource=" + a).json()["evidence"][0]["quote"] == TEXT
    assert client.post(G + "/generate?resource=" + a).json()["queued"] == 0
    assert (
        client.post(G + "/generate?resource=" + a + "&rebuild=true").json()["queued"]
        == 1
    )
    run()
    assert len(client.get(edge).json()["evidence"]) == 2
    assert client.delete(D + "/" + a).status_code == 204
    assert len(client.get(edge).json()["evidence"]) == 1
    client.patch(D + "/" + b, json={"body": "Different text."})
    assert client.get(G).json()["nodes"] == []
    client.patch(D + "/" + b, json={"body": TEXT})
    assert client.post(G + "/generate").json()["queued"] == 1
    run()
    ident = client.get(G + "?q=ml").json()["nodes"][0]["id"]
    register(client)
    assert not client.get(G).json()["nodes"]
    assert client.get(G + "/entities/" + ident).status_code == 404
    assert client.get(G + "?resource=" + b).status_code == 404
    assert client.post(G + "/generate?resource=" + b).status_code == 404


def test_graph_rate_recovery(client, monkeypatch):
    import asyncio

    from app.graph import jobs

    a, b = setup_graph(client, monkeypatch)
    client.post(G + "/generate")
    calls = []

    async def busy(spans):
        calls.append(True)
        if len(calls) == 1:
            exc = RuntimeError()
            exc.code = 429
            raise exc
        return {}, {}

    async def skip(t):
        assert t == 60

    monkeypatch.setattr(jobs, "extract", busy)
    with monkeypatch.context() as patch:
        patch.setattr(jobs.asyncio, "sleep", skip)
        asyncio.run(jobs.process(jobs.claim()))
    assert len(calls) == 2

    async def invalid(spans):
        raise ValueError("secret")

    monkeypatch.setattr(jobs, "extract", invalid)
    asyncio.run(jobs.process(jobs.claim()))
    assert client.get(G + "/status").json()["counts"] == {"empty": 1, "failed": 1}
    assert all(client.get(D + "/" + i).json()["status"] == "completed" for i in (a, b))
    assert client.post(G + "/generate").json()["queued"] == 1


def test_scoped_expansion_and_citation(client, monkeypatch):
    from uuid import UUID

    from sqlalchemy import select
    from sqlalchemy.exc import SQLAlchemyError
    from test_library import fake

    from app import ingestion, retrieval
    from app.ai import answers, embeddings
    from app.graph import expand, jobs
    from app.models import Chunk, Document

    a, b = map(UUID, setup_graph(client, monkeypatch))
    client.post(G + "/generate")
    for _ in range(2):
        token, spans = jobs.claim()
        jobs.publish(token, spans, validate(Extraction.model_validate(DATA), spans))
    monkeypatch.setattr(embeddings, "embed", lambda texts, query: fake(texts))
    with ingestion.sessions() as db:
        w = db.get(Document, a).workspace_id
        ca = db.scalar(select(Chunk.id).where(Chunk.document_id == a))
        cb = db.scalar(select(Chunk.id).where(Chunk.document_id == b))
        monkeypatch.setattr(retrieval, "semantic", lambda *args: [ca])
        monkeypatch.setattr(retrieval, "keywords", lambda *args: [])
        question = "How does ML use labeled data?"
        hits = retrieval.retrieve(db, w, [], question)
        assert [h.chunk_id for h in hits] == [ca, cb]
        assert not hits[0].graph_added and hits[1].graph_added
        passages = answers.excerpts(hits)
        cited = answers.verified([answers.Proof(id="S2.1")], passages)
        assert cited[0].graph_added and cited[0].quote in hits[1].content
        assert len(retrieval.retrieve(db, w, [a], question)) == 1
        assert len(retrieval.retrieve(db, w, [], question, graph=False)) == 1
        assert len(retrieval.retrieve(db, w, [], "Price of tea?")) == 1
        from test_chat import ask

        from app.ai import provider

        async def cite(system, payload, schema):
            yield '{"evidence":[{"id":"S2.1"}],"answer":"Labeled data.","suggestions":[]}'

        monkeypatch.setattr(provider, "generate", cite)
        event = ask(client, question=question)[-1]
        assert event["sources"][0]["graph_added"]
        assert event["sources"][0]["document_id"] == str(b)
        assert (
            client.get("/api/v1/conversations/" + event["thread"]["id"]).json()[
                "messages"
            ][-1]["sources"]
            == event["sources"]
        )
        monkeypatch.setattr(
            expand, "extra", lambda *a: (_ for _ in ()).throw(SQLAlchemyError())
        )
        assert len(retrieval.retrieve(db, w, [], question)) == 1


def test_incremental_sampling(client, monkeypatch):
    from test_library import fake, register

    from app.ai import embeddings
    from app.config import settings
    from app.graph import jobs

    register(client)
    monkeypatch.setattr(embeddings, "embed", fake)
    monkeypatch.setattr(settings, "graph_chunks", 1)
    doc = client.post(
        D + "/notes", json={"title": "Sampling", "body": (TEXT + " ") * 120}
    ).json()["id"]
    url = G + "/generate?resource=" + doc
    assert client.post(url).json()["queued"] == 1
    seen = set()
    for _ in range(2):
        token, spans = jobs.claim()
        assert not seen.intersection(token[2])
        seen.update(token[2])
        spans = {1: next(s for s in spans.values() if s[1] == TEXT)}
        jobs.publish(token, spans, validate(Extraction.model_validate(DATA), spans))
        if len(seen) == 1:
            assert client.post(url + "&enrich=true").json()["queued"] == 1
    edges = client.get(G + "?connected=true").json()["edges"]
    assert len(edges) == 1
    assert (
        len(client.get(G + "/relationships/" + edges[0]["id"]).json()["evidence"]) >= 2
    )
    assert client.post(G + "/generate?enrich=true").status_code == 422


def test_canonical_repair(client, monkeypatch):
    from uuid import UUID

    from sqlalchemy import select

    from app.graph import jobs
    from app.graph.canonical import reconcile
    from app.graph.extract import uncertain
    from app.ingestion import sessions
    from app.models import Document, Entity, Evidence, Relation

    a, _ = setup_graph(client, monkeypatch)
    client.post(G + "/generate")
    for i in range(2):
        token, spans = jobs.claim()
        result = validate(Extraction.model_validate(DATA), spans)
        jobs.publish(token, spans, result)
    with sessions.begin() as db:
        w = db.get(Document, UUID(a)).workspace_id
        rel = db.scalar(select(Relation).where(Relation.workspace_id == w))
        proof = db.scalar(select(Evidence).where(Evidence.relation_id == rel.id))
        alt = Entity(name="ML", normalized="ml", workspace_id=w, kind="method")
        db.add(alt)
        db.flush()
        other = Relation(
            workspace_id=w, source=alt.id, target=rel.target, kind=rel.kind
        )
        db.add(other)
        db.flush()
        proof.relation_id = other.id
        db.flush()
        for _ in range(2):
            reconcile(db, w)
            assert (
                len(db.scalars(select(Entity).where(Entity.workspace_id == w)).all())
                == 2
            )
            assert (
                len(
                    db.scalars(select(Relation).where(Relation.workspace_id == w)).all()
                )
                == 1
            )
            assert (
                len(
                    db.scalars(
                        select(Evidence).where(
                            Evidence.workspace_id == w,
                            Evidence.relation_id.is_not(None),
                        )
                    ).all()
                )
                == 2
            )
    assert uncertain("Products like Delta are based on Atlas.", "DEPENDS_ON")
    assert not uncertain("Delta depends on Atlas.", "DEPENDS_ON")


def test_explicit_relationships():
    terms = [{"name": t, "kind": "method", "passage": 1} for t in ("Harbor", "Atlas")]
    ex = Extraction.model_validate({"entities": terms, "relationships": []})
    assert len(validate(ex, {1: (1, "Harbor depends on Atlas.", None)})[1]) == 1
    assert not validate(ex, {1: (1, "Harbor might depend on Atlas.", None)})[1]


def test_component_order():
    from app.routers.graph import components

    rows = [SimpleNamespace(id=i, normalized=str(i)) for i in range(6)]
    links = [SimpleNamespace(source=i, target=j) for i, j in [(0, 4), (2, 4), (1, 3)]]
    ordered = components(rows, links, True)
    assert {e.id for e in ordered[:3]} == {0, 4, 2}
    assert len(ordered) == 5
    assert len(components(rows, links, False)) == 6


def test_direction_and_predicate_boundaries():
    def facts(predicate):
        fact = {**DATA["relationships"][0], "predicate": predicate}
        result = Extraction.model_validate({"entities": [], "relationships": [fact]})
        return validate(
            result, {1: (1, f"Machine Learning {predicate} labeled data.", None)}
        )[1]

    assert not facts("causes")
    source, target, kind, _ = next(iter(facts("is used by")))
    assert (source[0], kind, target[0]) == ("labeled data", "USES", "machine learning")
