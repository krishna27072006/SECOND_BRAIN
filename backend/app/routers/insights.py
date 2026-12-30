"""On-demand library features. Never retrieve generated text as evidence."""

import asyncio
from threading import Lock
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pgvector.sqlalchemy import avg
from sqlalchemy import func, select

from ..ai import answers, embeddings
from ..dependencies import DB, CurrentUser, limiter
from ..models import Chunk, Document
from ..retrieval import coverage
from ..schemas import Resource
from .chat import failure
from .documents import find

router = APIRouter(prefix="/documents", tags=["documents"])
_guard = Lock()
_generating = set()


@router.get("/{document_id}/related", response_model=list[Resource])
def related(document_id: UUID, user: CurrentUser, db: DB):
    doc = find(user, db, document_id)
    if doc.status != "completed":
        return []
    model, dim = embeddings.profile()
    centers = (
        select(Chunk.document_id, avg(Chunk.embedding).label("center"))
        .join(Document)
        .where(
            Document.workspace_id == doc.workspace_id,
            Document.status == "completed",
            Chunk.embedding_model == model,
            func.vector_dims(Chunk.embedding) == dim,
        )
        .group_by(Chunk.document_id)
        .cte()
    )
    origin = (
        select(centers.c.center)
        .where(centers.c.document_id == doc.id)
        .scalar_subquery()
    )
    distance = centers.c.center.cosine_distance(origin)
    return db.scalars(
        select(Document)
        .join(centers, centers.c.document_id == Document.id)
        .where(
            Document.workspace_id == doc.workspace_id,
            Document.id != doc.id,
            distance <= 0.45,
        )
        .order_by(distance, Document.id)
        .limit(3)
    ).all()


async def generate(hits):
    async with asyncio.timeout(45):
        async for kind, result in answers.answer(
            "Summarize this resource in its original language. Use plain text with a short overview, Key concepts and Important takeaways. Keep it under 220 words.",
            [],
            hits,
            broad=True,
            summary=True,
        ):
            if kind == "result":
                text, sources, _ = result
                if not sources:
                    raise HTTPException(
                        422, "There is insufficient verified text to summarize."
                    )
                return {
                    "text": text,
                    "sources": [s.model_dump(mode="json") for s in sources],
                }
    raise answers.InvalidEvidence


@router.post("/{document_id}/summary")
@limiter.limit("10/minute")
def summarize(request: Request, document_id: UUID, user: CurrentUser, db: DB):
    doc = find(user, db, document_id)
    if doc.status != "completed":
        raise HTTPException(409, "Wait for indexing to finish.")
    if doc.summary:
        return doc.summary
    with _guard:
        if document_id in _generating:
            raise HTTPException(
                409, "A summary is already being generated. Reopen the preview shortly."
            )
        _generating.add(document_id)
    try:
        db.refresh(doc)
        if doc.summary:
            return doc.summary
        digest = doc.content_hash
        hits = coverage(db, doc.workspace_id, [doc.id])
        db.commit()
        try:
            summary = asyncio.run(generate(hits))
        except Exception as exc:  # noqa: BLE001 - redact provider details
            raise failure(exc) from None
        db.expire_all()
        current = find(user, db, document_id, True)
        if current.status != "completed" or current.content_hash != digest:
            raise HTTPException(
                409, "Resource changed. Retry with the updated content."
            )
        current.summary = summary
        db.commit()
        return summary
    finally:
        with _guard:
            _generating.discard(document_id)
