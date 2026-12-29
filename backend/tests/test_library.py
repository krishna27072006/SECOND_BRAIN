from uuid import uuid4

import pymupdf
import pytest
from sqlalchemy import func, select

from app import ingestion
from app.ai import embeddings
from app.config import settings
from app.models import Chunk, Document

ROOT = "/api/v1/documents"
NOTE = {"title": "Research", "body": "A useful observation", "tags": ["study"]}


def register(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Reader",
            "email": f"{uuid4()}@example.com",
            "password": str(uuid4()),
        },
    )
    assert response.status_code == 201


def fake(texts):
    model, size = embeddings.profile()
    return model, [[1.0] * size for _ in texts]


@pytest.fixture()
def library(client, monkeypatch):
    register(client)
    monkeypatch.setattr(embeddings, "embed", fake)
    return client


def test_notes(library, monkeypatch):
    result = library.post(ROOT + "/notes", json=NOTE)
    assert result.status_code == 202, result.text
    path = ROOT + "/" + result.json()["id"]
    assert library.get(path).json()["status"] == "completed"
    assert library.post(ROOT + "/notes", json=NOTE).status_code == 409
    assert library.post(path + "/retry").status_code == 409
    monkeypatch.setattr(
        embeddings, "embed", lambda texts: pytest.fail("Unnecessary embedding")
    )
    assert (
        library.patch(
            path, json={"title": "Revised", "tags": ["one", "two"]}
        ).status_code
        == 200
    )
    monkeypatch.setattr(embeddings, "embed", fake)
    assert library.patch(path, json={"body": "new text"}).status_code == 200
    detail = library.get(path).json()
    assert detail["preview"] == [{"page": None, "content": "new text"}]
    assert detail["tags"] == ["one", "two"]
    register(library)
    assert library.get(ROOT).json() == []
    assert library.get(path).status_code == 404
    assert library.patch(path, json={"body": "other"}).status_code == 404
    assert library.delete(path).status_code == 404
    assert library.post(path + "/retry").status_code == 404
    assert (
        library.post(ROOT + "/notes", json={**NOTE, "body": "new text"}).status_code
        == 202
    )


def pdf_bytes(blank=False):
    with pymupdf.open() as pdf:
        for text in ["Alpha", "Beta"]:
            page = pdf.new_page()
            if not blank:
                page.insert_text((72, 72), text)
        return pdf.tobytes()


def upload(client, data):
    return client.post(
        ROOT + "/upload",
        files={"file": ("../../outside.pdf", data, "application/pdf")},
        data={"title": "Paper", "tags": "pdf, study"},
    )


def test_pdf(library, tmp_path):
    data = pdf_bytes()
    result = upload(library, data)
    assert result.status_code == 202, result.text
    path = ROOT + "/" + result.json()["id"]
    assert upload(library, data).status_code == 409
    [saved] = tmp_path.rglob("*.pdf")
    assert saved.name == result.json()["id"] + ".pdf" and saved.read_bytes() == data
    detail = library.get(path).json()
    assert detail["preview"] == [
        {"page": 1, "content": "Alpha"},
        {"page": 2, "content": "Beta"},
    ], detail
    assert library.patch(path, json={"body": "replace"}).status_code == 422
    with ingestion.sessions() as db:
        assert (
            db.scalar(
                select(func.vector_dims(Chunk.embedding)).where(
                    Chunk.document_id == result.json()["id"]
                )
            )
            == embeddings.profile()[1]
        )
    assert library.delete(path).status_code == 204
    assert not saved.exists()
    with ingestion.sessions() as db:
        assert not db.scalar(
            select(Chunk).where(Chunk.document_id == result.json()["id"])
        )


def test_rejection(library, monkeypatch):
    monkeypatch.setattr(settings, "max_pdf_mb", 1)
    assert upload(library, b"not pdf").status_code == 422
    assert upload(library, b"%PDF-broken").status_code == 422
    assert upload(library, b"x" * 1100000).status_code == 413
    assert (
        library.post(
            ROOT + "/upload", files={"file": ("a.exe", pdf_bytes(), "application/pdf")}
        ).status_code
        == 415
    )
    assert library.post(ROOT + "/notes", json={**NOTE, "body": " "}).status_code == 422
    result = upload(library, pdf_bytes(True))
    assert library.get(ROOT + "/" + result.json()["id"]).json()["status"] == "failed"


def test_retry_and_interrupt(library, monkeypatch):
    def failed(texts):
        raise RuntimeError("sensitive provider response")

    monkeypatch.setattr(embeddings, "embed", failed)
    result = library.post(ROOT + "/notes", json=NOTE)
    path = ROOT + "/" + result.json()["id"]
    detail = library.get(path).json()
    assert detail["status"] == "failed" and "sensitive" not in detail["error"]
    monkeypatch.setattr(embeddings, "embed", fake)
    assert library.post(path + "/retry").status_code == 202
    assert library.get(path).json()["chunk_count"] == 1
    with ingestion.sessions.begin() as db:
        doc = db.get(Document, result.json()["id"])
        doc.status = "processing"
    ingestion.recover()
    assert library.get(path).json()["status"] == "failed"
    assert library.post(path + "/retry").status_code == 202
    assert len(library.get(path).json()["preview"]) == 1


def test_overlap(monkeypatch):
    monkeypatch.setattr(settings, "chunk_size", 4)
    monkeypatch.setattr(settings, "chunk_overlap", 1)
    assert list(ingestion.split("a b c d e f g")) == ["a b c d", "d e f g"]


def test_model_switch_requires_atomic_rebuild(library, monkeypatch):
    from app.reembed import ensure_compatible, regenerate

    result = library.post(ROOT + "/notes", json=NOTE)
    assert library.get(ROOT + "/" + result.json()["id"]).json()["status"] == "completed"
    with ingestion.sessions.begin() as db:
        chunk = db.scalar(select(Chunk).where(Chunk.document_id == result.json()["id"]))
        chunk.embedding_model = "incompatible-same-size"
        with pytest.raises(RuntimeError):
            ensure_compatible(db)
        chunk.embedding = [1.0, 2.0]
        chunk.embedding_model = embeddings.profile()[0]
        with pytest.raises(RuntimeError):
            ensure_compatible(db)
        assert regenerate(db) == 1
        ensure_compatible(db)
        assert regenerate(db) == 0


def test_live_gemini(client):
    import os

    if os.getenv("LIVE_GEMINI") != "1":
        pytest.skip("Opt in to live API calls with LIVE_GEMINI=1")
    assert settings.embedding_provider == "gemini"
    register(client)
    result = upload(client, pdf_bytes())
    detail = client.get(ROOT + "/" + result.json()["id"]).json()
    assert detail["status"] == "completed", detail["error"]
    with ingestion.sessions() as db:
        rows = db.scalars(
            select(Chunk)
            .where(Chunk.document_id == detail["id"])
            .order_by(Chunk.position)
        ).all()
        assert [row.page for row in rows] == [1, 2]
        assert all(
            (row.embedding_model, len(row.embedding)) == embeddings.profile()
            for row in rows
        )
        assert (
            db.scalar(
                select(Chunk.embedding.l2_distance(rows[1].embedding)).where(
                    Chunk.id == rows[0].id
                )
            )
            > 0
        )


def test_live_provider_change(monkeypatch):
    import os

    from sqlalchemy import text

    from app.reembed import ensure_compatible, regenerate

    if os.getenv("LIVE_MODEL_SWITCH") != "1":
        pytest.skip("Opt in to the local model download and live Gemini call")
    # Shadow the permanent table for this connection. No real chunks are read or sent.
    with ingestion.sessions.begin() as db:
        db.execute(
            text(
                "CREATE TEMP TABLE document_chunks (LIKE public.document_chunks INCLUDING ALL) ON COMMIT DROP"
            )
        )
        monkeypatch.setattr(settings, "embedding_provider", "local")
        content = "A synthetic sample about mountain ranges."
        model, values = embeddings.embed([content])
        assert len(values[0]) == 256
        db.add(
            Chunk(
                document_id=uuid4(),
                position=0,
                content=content,
                embedding_model=model,
                embedding=values[0],
            )
        )
        db.flush()
        ensure_compatible(db)
        monkeypatch.setattr(settings, "embedding_provider", "gemini")
        with pytest.raises(RuntimeError):
            ensure_compatible(db)
        assert regenerate(db) == 1
        ensure_compatible(db)
        assert db.scalar(select(func.vector_dims(Chunk.embedding))) == 768
        assert regenerate(db) == 0
