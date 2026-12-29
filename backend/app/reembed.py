"""Offline maintenance for changing embedding models. Run with the API stopped."""

import logging

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from .ai import embeddings
from .database import engine
from .models import Chunk


def incompatible():
    name, dimensions = embeddings.profile()
    return or_(
        Chunk.embedding_model != name, func.vector_dims(Chunk.embedding) != dimensions
    )


def ensure_compatible(db: Session):
    if db.scalar(select(Chunk.id).where(incompatible()).limit(1)) is not None:
        raise RuntimeError(
            "Embedding configuration changed. Stop the API and run python -m app.reembed before starting."
        )


def lock_writes(db: Session):
    db.execute(text("LOCK TABLE document_chunks IN SHARE ROW EXCLUSIVE MODE"))


def regenerate(db: Session):
    lock_writes(db)
    count = 0
    while True:
        rows = db.scalars(select(Chunk).where(incompatible()).limit(32)).all()
        if not rows:
            return count
        model, vectors = embeddings.embed([row.content for row in rows])
        for row, vector in zip(rows, vectors, strict=True):
            if (model, len(vector)) != embeddings.profile():
                raise ValueError("Unexpected embedding profile")
            row.embedding_model = model
            row.embedding = vector
            count += 1
        db.flush()


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        with Session(engine) as session, session.begin():
            total = regenerate(session)
            ensure_compatible(session)
    except Exception as exc:  # noqa: BLE001 - never print provider payloads
        raise SystemExit(
            f"Rebuild failed ({type(exc).__name__}). No changes committed."
        ) from None
    print("Rebuilt", total, "chunks using", *embeddings.profile())
