"""Scoped candidate lists. Only ranks, never raw scores, are fused."""

import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .ai import embeddings
from .models import Chunk, Document
from .schemas import Passage

CANDIDATES = 16
TOP_K = 5


def validate_scope(db, workspace, ids):
    scope = select(Document.id).where(
        Document.workspace_id == workspace, Document.status == "completed"
    )
    if ids:
        if set(db.scalars(scope.where(Document.id.in_(ids)))) != set(ids):
            raise HTTPException(404, "Selected resources are unavailable.")
        return True
    return db.scalar(scope.limit(1)) is not None


def fuse(*lists, k=60):
    scores = {}
    for hits in lists:
        for rank, key in enumerate(hits, 1):
            scores[key] = scores.get(key, 0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


def candidates(db: Session, workspace: UUID, ids: list[UUID], vector):
    model, dim = embeddings.profile()
    if len(vector) != dim:
        raise ValueError("Query embedding dimension mismatch")
    query = (
        select(Chunk.id)
        .join(Document)
        .where(
            Document.workspace_id == workspace,
            Document.status == "completed",
            Chunk.embedding_model == model,
            func.vector_dims(Chunk.embedding) == dim,
        )
    )
    return query.where(Document.id.in_(ids)) if ids else query


def semantic(db, scope, vector):
    return db.scalars(
        scope.order_by(Chunk.embedding.cosine_distance(vector), Chunk.id).limit(
            CANDIDATES
        )
    ).all()


def keywords(db, scope, question):
    terms = list(dict.fromkeys(re.findall(r"[\w-]+", question.lower())))[:40]
    if not terms:
        return []
    query = func.websearch_to_tsquery("english", " OR ".join(terms))
    rank = func.ts_rank_cd(Chunk.search_vector, query)
    return db.scalars(
        scope.where(Chunk.search_vector.op("@@")(query))
        .order_by(rank.desc(), Chunk.id)
        .limit(CANDIDATES)
    ).all()


def retrieve(db, workspace, ids, question, previous=""):
    # Scope must be authorized by the caller before embedding any text.
    query = question
    if previous and re.search(
        r"\b(it|they|its|their|that|those|this|them|above|more)\b",
        question,
        re.IGNORECASE,
    ):
        query = previous[:300] + "\n" + question
    model, rows = embeddings.embed([query], query=True)
    if model != embeddings.profile()[0]:
        raise ValueError("Query model mismatch")
    scope = candidates(db, workspace, ids, rows[0])
    best = fuse(semantic(db, scope, rows[0]), keywords(db, scope, query))[:TOP_K]
    data = db.execute(
        select(Chunk.id, Chunk.document_id, Document.title, Chunk.page, Chunk.content)
        .join(Document)
        .where(
            Document.workspace_id == workspace,
            Chunk.id.in_(best),
            Document.status == "completed",
        )
    )
    passages = {
        key: Passage(
            chunk_id=key,
            document_id=doc,
            title=title,
            page=page,
            content=content[:4000],
        )
        for key, doc, title, page, content in data
    }
    return [passages[key] for key in best if key in passages]
